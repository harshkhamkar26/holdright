"""Honest event-time debit-hold simulation harness (HoldRight vs 5 baselines)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from holdright.domain import (
    AccountArchetype,
    EventType,
    EvidenceEvent,
    ReplayEvent,
    TransactionEvent,
)
from holdright.features import CausalFeatureExtractor
from holdright.ingestion import SCENARIO_FAMILIES, ScenarioCase, generate_scenario
from holdright.policy import (
    AnalystCapacityQueue,
    AuditLog,
    BaseHoldPolicy,
    HoldAction,
)
from holdright.replay import EventTimeReplayEngine
from holdright.scoring import score_rules_v1_one
from holdright.tracing import MultiRuleTracer, ProportionalTracer

# Observable KYC-level innocent-harm cost (never reads ground-truth fraud label).
_KYC_C_FP: dict[AccountArchetype, float] = {
    AccountArchetype.MERCHANT: 4.0,
    AccountArchetype.SALARY: 3.5,
    AccountArchetype.CORP: 3.0,
    AccountArchetype.VICTIM: 3.0,
    AccountArchetype.MULE: 1.0,  # unknown at runtime -> treated neutrally below!
    AccountArchetype.COLLECTOR: 1.0,
    AccountArchetype.OFFRAMP_OPAQUE: 1.0,
    AccountArchetype.UNKNOWN: 1.0,
}


def observable_c_fp(archetype: AccountArchetype) -> float:
    """Realistic KYC-tier friction cost without leaking illicit/clean labels.

    Crucially, MULE, COLLECTOR, and UNKNOWN all receive the exact same neutral
    cost `1.0`; only established MERCHANT/SALARY/CORP profiles carry higher friction.
    """
    return _KYC_C_FP.get(archetype, 1.0)


@dataclass(frozen=True, slots=True)
class CaseResult:
    case_id: str
    family: str
    policy_name: str
    seed_amount_minor: int
    intercepted_minor: int
    intercept_pct: float
    escaped_offramp_minor: int
    innocent_inr_days: float
    wrong_hold_accounts: int
    decision_latency_min: float | None
    hold_changes: int
    escalations: int
    audit_ok: bool


@dataclass(frozen=True, slots=True)
class AggregateResult:
    policy_name: str
    n_cases: int
    mean_intercept_pct: float
    total_stolen_intercepted_inr: float
    total_stolen_seed_inr: float
    weighted_intercept_pct: float
    total_innocent_inr_days: float
    total_wrong_hold_accounts: int
    mean_decision_latency_min: float | None
    total_hold_changes: int
    total_escalations: int
    queue_reviewed: int
    queue_expired: int
    queue_expiry_rate: float


def simulate_case(
    case: ScenarioCase,
    policy: BaseHoldPolicy,
    *,
    horizon: timedelta = timedelta(days=7),
    c_fn: float = 2.0,
    audit_log: AuditLog | None = None,
    analyst_queue: AnalystCapacityQueue | None = None,
    risk_floor: float = 0.0,
) -> CaseResult:
    """Simulate one case end-to-end with real hold blocking and integral metrics."""
    audit = audit_log if audit_log is not None else AuditLog()
    labels_by_acct = {
        lbl.entity_id: lbl.is_illicit for lbl in case.labels if lbl.label_kind == "account_fraud"
    }

    # Causal feature extractor + rules-v1 scorer (never sees labels or future events).
    feat_ext = CausalFeatureExtractor()
    acct_risk: dict[str, float] = {}

    tracer = MultiRuleTracer(case.case_id, accounts=case.accounts)
    # Shadow ground-truth proportional tracker over actual executed transfers only.
    shadow_gt = ProportionalTracer(accounts=case.accounts)

    holds: dict[str, int] = {}
    ever_held_accts: set[str] = set()
    cleared_accts: set[str] = set()
    init_done_accts: set[str] = set()
    hold_changes = 0
    escalations = 0

    seed_tx_time: datetime | None = None
    first_hold_time: datetime | None = None
    last_eval_time: datetime | None = None
    innocent_minor_seconds = 0.0

    def _accrue_innocent_time(now: datetime) -> None:
        nonlocal last_eval_time, innocent_minor_seconds
        if last_eval_time is not None and now > last_eval_time:
            dt_sec = (now - last_eval_time).total_seconds()
            for acct_id, held in holds.items():
                if held <= 0 or shadow_gt.is_offramp(acct_id):
                    continue
                true_t = shadow_gt.tainted_balance(acct_id)
                innocent_held = max(0, held - true_t)
                innocent_minor_seconds += innocent_held * dt_sec
        last_eval_time = now

    def _run_policy_sweep(event_id: str, now: datetime) -> None:
        nonlocal first_hold_time, hold_changes, escalations
        if not tracer.is_active:
            return
        for snap in tracer.snapshot_all_touched(event_id=event_id, as_of_time=now):
            acct_id = snap.account_id
            prev_hold = holds.get(acct_id, 0)
            is_init = acct_id not in init_done_accts
            arch = case.accounts[acct_id].archetype if acct_id in case.accounts else AccountArchetype.UNKNOWN
            c_fp = observable_c_fp(arch)
            p_risk = max(risk_floor, acct_risk.get(acct_id, 0.25))
            is_cleared = acct_id in cleared_accts
            oracle_illicit = labels_by_acct.get(acct_id, False)

            out = policy.decide(
                snap,
                risk_prob=p_risk,
                current_hold_minor=prev_hold,
                c_fp=c_fp,
                c_fn=c_fn,
                is_init=is_init,
                customer_cleared=is_cleared,
                oracle_is_illicit=oracle_illicit,
            )
            init_done_accts.add(acct_id)

            if out.action in (
                HoldAction.INIT_HOLD,
                HoldAction.INCREASE,
                HoldAction.REDUCE,
                HoldAction.RELEASE,
            ):
                holds[acct_id] = out.new_hold_minor
                if out.new_hold_minor != prev_hold:
                    hold_changes += 1
                if out.new_hold_minor > 0:
                    ever_held_accts.add(acct_id)
                    if first_hold_time is None:
                        first_hold_time = now
                audit.append(
                    case_id=case.case_id,
                    account_id=acct_id,
                    event_id=event_id,
                    decided_at=now,
                    action=out.action,
                    prev_hold_minor=prev_hold,
                    new_hold_minor=out.new_hold_minor,
                    reason_code=out.reason_code,
                    reason_detail=out.reason_detail,
                    policy_version=policy.policy_name,
                )
            if out.escalate and not snap.is_offramp:
                escalations += 1
                if analyst_queue is not None:
                    analyst_queue.enqueue(
                        case_id=case.case_id,
                        account_id=acct_id,
                        enqueued_at=now,
                        value_at_risk_minor=snap.floor_minor + snap.band_minor,
                        risk_prob=p_risk,
                    )

    engine = EventTimeReplayEngine(case.events)
    horizon_end: datetime | None = None

    for ev, _ in engine.stream():
        now = ev.visible_time
        _accrue_innocent_time(now)
        if analyst_queue is not None:
            analyst_queue.process_until(now)

        if isinstance(ev.payload, TransactionEvent):
            tx = ev.payload
            if tx.tx_id == case.seed_tx_id:
                seed_tx_time = tx.event_time
                horizon_end = tx.event_time + horizon

            # Real hold enforcement: blocked outflow never leaves the account!
            active_hold = holds.get(tx.from_account_id, 0)
            bal = shadow_gt.balance(tx.from_account_id)
            spendable = max(0, bal - active_hold)
            exec_amt = min(tx.amount_paid_minor, spendable)

            if exec_amt > 0:
                exec_tx = (
                    tx
                    if exec_amt == tx.amount_paid_minor
                    else TransactionEvent(
                        tx_id=tx.tx_id,
                        event_time=tx.event_time,
                        visible_time=tx.visible_time,
                        from_account_id=tx.from_account_id,
                        to_account_id=tx.to_account_id,
                        amount_paid_minor=exec_amt,
                        payment_currency=tx.payment_currency,
                        amount_received_minor=exec_amt,
                        receiving_currency=tx.receiving_currency,
                        channel=tx.channel,
                        source=tx.source,
                        is_self_loop=tx.is_self_loop,
                        is_fx_mismatch=tx.is_fx_mismatch,
                        case_hint=tx.case_hint,
                    )
                )
                feats = feat_ext.extract_and_update(exec_tx)
                score, _ = score_rules_v1_one(feats)
                # Track running max causal risk observed on recipient account.
                acct_risk[exec_tx.to_account_id] = max(
                    acct_risk.get(exec_tx.to_account_id, 0.0), score
                )
                shadow_gt.apply_transfer(exec_tx, is_seed=(exec_tx.tx_id == case.seed_tx_id))
                tracer.observe_transaction(exec_tx)

            if tracer.is_active:
                _run_policy_sweep(tx.tx_id, now)

        elif isinstance(ev.payload, EvidenceEvent):
            eev = ev.payload
            if eev.event_type == EventType.COMPLAINT_REPORTED and not tracer.is_active:
                if any(
                    isinstance(e.payload, TransactionEvent) and e.payload.tx_id == case.seed_tx_id
                    for e in case.events
                ):
                    tracer.activate_case(case.seed_tx_id)
                _run_policy_sweep(eev.event_id, now)
            elif eev.event_type == EventType.CUSTOMER_EXPLANATION and eev.account_id:
                hint = dict(eev.payload).get("outcome_hint")
                if hint == "invoice_verified":
                    cleared_accts.add(eev.account_id)
                _run_policy_sweep(eev.event_id, now)

    if horizon_end is not None and (last_eval_time is None or horizon_end > last_eval_time):
        _accrue_innocent_time(horizon_end)

    intercepted = 0
    escaped = 0
    for acct_id in case.accounts:
        if shadow_gt.is_offramp(acct_id):
            escaped += shadow_gt.tainted_balance(acct_id)
        else:
            intercepted += min(holds.get(acct_id, 0), shadow_gt.tainted_balance(acct_id))

    wrong_holds = sum(
        1 for acct_id in ever_held_accts if labels_by_acct.get(acct_id) is False
    )
    latency = (
        (first_hold_time - seed_tx_time).total_seconds() / 60.0
        if (first_hold_time is not None and seed_tx_time is not None)
        else None
    )
    audit_ok, _ = audit.verify_integrity()

    return CaseResult(
        case_id=case.case_id,
        family=case.family,
        policy_name=policy.policy_name,
        seed_amount_minor=case.seed_amount_minor,
        intercepted_minor=intercepted,
        intercept_pct=100.0 * intercepted / case.seed_amount_minor if case.seed_amount_minor else 0.0,
        escaped_offramp_minor=escaped,
        innocent_inr_days=innocent_minor_seconds / (100.0 * 86400.0),
        wrong_hold_accounts=wrong_holds,
        decision_latency_min=latency,
        hold_changes=hold_changes,
        escalations=escalations,
        audit_ok=audit_ok,
    )


def generate_mixed_workload(
    *,
    complaint_lag: timedelta = timedelta(minutes=30),
    n_seeds: int = 6,
    include_customer_reply: bool = True,
) -> list[ScenarioCase]:
    """Build a balanced 42-case mixed workload across all 7 families."""
    cases: list[ScenarioCase] = []
    for s in range(n_seeds):
        for fam_idx, fam in enumerate(SCENARIO_FAMILIES):
            cases.append(
                generate_scenario(
                    fam,
                    complaint_lag=complaint_lag,
                    seed=100 + s * 31 + fam_idx,
                    include_customer_reply=(include_customer_reply and fam == "innocent_merchant"),
                )
            )
    return cases


def evaluate_workload(
    cases: list[ScenarioCase],
    policy: BaseHoldPolicy,
    *,
    daily_capacity: int = 15,
    horizon: timedelta = timedelta(days=7),
) -> tuple[AggregateResult, list[CaseResult]]:
    audit = AuditLog()
    queue = AnalystCapacityQueue(daily_capacity=daily_capacity)
    per_case: list[CaseResult] = []
    for case in cases:
        per_case.append(
            simulate_case(
                case,
                policy,
                horizon=horizon,
                audit_log=audit,
                analyst_queue=queue,
            )
        )
    qrep = queue.finalize()
    total_seed = sum(r.seed_amount_minor for r in per_case)
    total_int = sum(r.intercepted_minor for r in per_case)
    latencies = [r.decision_latency_min for r in per_case if r.decision_latency_min is not None]

    agg = AggregateResult(
        policy_name=policy.policy_name,
        n_cases=len(per_case),
        mean_intercept_pct=sum(r.intercept_pct for r in per_case) / len(per_case) if per_case else 0.0,
        total_stolen_intercepted_inr=total_int / 100.0,
        total_stolen_seed_inr=total_seed / 100.0,
        weighted_intercept_pct=100.0 * total_int / total_seed if total_seed else 0.0,
        total_innocent_inr_days=sum(r.innocent_inr_days for r in per_case),
        total_wrong_hold_accounts=sum(r.wrong_hold_accounts for r in per_case),
        mean_decision_latency_min=(sum(latencies) / len(latencies)) if latencies else None,
        total_hold_changes=sum(r.hold_changes for r in per_case),
        total_escalations=sum(r.escalations for r in per_case),
        queue_reviewed=qrep.reviewed,
        queue_expired=qrep.expired,
        queue_expiry_rate=qrep.expiry_rate,
    )
    return agg, per_case
