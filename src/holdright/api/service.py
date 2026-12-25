"""Shared case-inspection and live simulation service for FastAPI and Streamlit."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import timedelta
from pathlib import Path
from typing import Any

from holdright.domain import EventType, TransactionEvent
from holdright.eval import simulate_case
from holdright.ingestion import SCENARIO_FAMILIES, generate_scenario
from holdright.policy import (
    AuditLog,
    BaseHoldPolicy,
    BaselineStaticPolicy,
    HoldRightPolicy,
    OracleHindsightPolicy,
)
from holdright.replay import EventTimeReplayEngine
from holdright.tracing import MultiRuleTracer
from holdright.workflow import ApproverRole, CaseWorkflowConfig, CaseWorkflowEngine

REPO_ROOT = Path(__file__).resolve().parents[3]
REPORTS_DIR = REPO_ROOT / "reports"

POLICY_REGISTRY: tuple[str, ...] = (
    "holdright_cost_init",
    "holdright_start_low",
    "full_freeze",
    "onetime_fifo",
    "onetime_prop",
    "onetime_ceiling",
    "oracle_hindsight",
)


def build_policy(name: str) -> BaseHoldPolicy:
    if name == "holdright_cost_init":
        return HoldRightPolicy(policy_name="holdright_cost_init", alpha_init=None)
    if name == "holdright_start_low":
        return HoldRightPolicy(policy_name="holdright_start_low", alpha_init=0.0)
    if name in ("full_freeze", "onetime_fifo", "onetime_prop", "onetime_ceiling"):
        return BaselineStaticPolicy(name)
    if name == "oracle_hindsight":
        return OracleHindsightPolicy()
    raise ValueError(f"Unknown policy {name!r}; expected one of {POLICY_REGISTRY}")


def list_cases(lag_minutes: int = 30) -> list[dict[str, Any]]:
    lag = timedelta(minutes=lag_minutes)
    out: list[dict[str, Any]] = []
    for idx, fam in enumerate(SCENARIO_FAMILIES):
        c = generate_scenario(
            fam,
            complaint_lag=lag,
            seed=42 + idx,
            include_customer_reply=(fam == "innocent_merchant"),
        )
        out.append(
            {
                "family": fam,
                "case_id": c.case_id,
                "seed_tx_id": c.seed_tx_id,
                "seed_inr": round(c.seed_amount_minor / 100.0, 2),
                "n_accounts": len(c.accounts),
                "n_events": len(c.events),
                "complaint_lag_minutes": lag_minutes,
                "notes": c.notes,
            }
        )
    return out


def _build_workflow_preview(case_id: str, account_id: str, seed_tx_id: str, created_at) -> dict[str, Any]:
    wf = CaseWorkflowEngine(config=CaseWorkflowConfig(lea_timer_anchor="police_reference"))
    rec = wf.create_case(
        case_id=case_id,
        account_id=account_id,
        seed_tx_id=seed_tx_id,
        maker_id="ANALYST-01",
        created_at=created_at,
    )
    wf.submit_for_approval(rec, now=created_at, proposed_hold_minor=100_000, event_id=f"SUB-{case_id}")
    wf.approve_and_place_hold(
        rec,
        approver_id="OFFICER-02",
        approver_role=ApproverRole.SENIOR_OFFICER,
        hold_amount_minor=100_000,
        now=created_at,
        event_id=f"APP-{case_id}",
    )
    return {
        "status": rec.status.value,
        "maker_id": rec.maker_id,
        "approver_id": rec.approver_id,
        "approver_role": rec.approver_role.value if rec.approver_role else None,
        "hold_placed_at": rec.hold_placed_at.isoformat() if rec.hold_placed_at else None,
        "notice_sent_at": rec.notice_sent_at.isoformat() if rec.notice_sent_at else None,
        "customer_reply_due_at": rec.customer_reply_due_at.isoformat() if rec.customer_reply_due_at else None,
        "lea_timer_anchor": wf.config.lea_timer_anchor,
        "lea_wait_days": wf.config.lea_wait_days,
        "grievance_resolution_days": wf.config.grievance_resolution_days,
        "retain_until": rec.retain_until.isoformat() if rec.retain_until else None,
        "note": "Mapped to RBI/2026-27/311 excerpts (eff. 1 Jul 2027). Does not claim compliance.",
    }


def get_case_bundle(
    family: str,
    *,
    lag_minutes: int = 30,
    policy_name: str = "holdright_cost_init",
    include_customer_reply: bool = True,
) -> dict[str, Any]:
    if family not in SCENARIO_FAMILIES:
        raise KeyError(f"Unknown scenario family {family!r}")
    policy = build_policy(policy_name)
    case = generate_scenario(
        family,
        complaint_lag=timedelta(minutes=lag_minutes),
        seed=42,
        include_customer_reply=(include_customer_reply and family == "innocent_merchant"),
    )

    # Trace snapshot (read-only trail view over raw scenario stream).
    tracer = MultiRuleTracer(case.case_id, accounts=case.accounts)
    engine = EventTimeReplayEngine(case.events)
    edges: list[dict[str, Any]] = []
    last_ts = None
    complaint_ts = None

    for ev, _ in engine.stream():
        last_ts = ev.visible_time
        if isinstance(ev.payload, TransactionEvent):
            tx = ev.payload
            tracer.observe_transaction(tx)
            edges.append(
                {
                    "tx_id": tx.tx_id,
                    "event_time": tx.event_time.isoformat(),
                    "from_account": tx.from_account_id,
                    "to_account": tx.to_account_id,
                    "amount_inr": round(tx.amount_paid_minor / 100.0, 2),
                    "channel": tx.channel,
                    "is_seed": tx.tx_id == case.seed_tx_id,
                }
            )
        elif ev.event_type == EventType.COMPLAINT_REPORTED:
            complaint_ts = ev.visible_time
            tracer.activate_case(case.seed_tx_id)

    assert last_ts is not None
    snapshots = tracer.snapshot_all_touched(event_id="TRAIL", as_of_time=last_ts)
    nodes = []
    for acct_id, acct in sorted(case.accounts.items()):
        sn = next((s for s in snapshots if s.account_id == acct_id), None)
        nodes.append(
            {
                "account_id": acct_id,
                "bank_id": acct.bank_id,
                "archetype": acct.archetype.value,
                "is_offramp": sn.is_offramp if sn else (acct.archetype.value == "offramp_opaque"),
                "balance_inr": round((sn.balance_minor if sn else acct.initial_balance_minor) / 100.0, 2),
                "fifo_inr": round((sn.fifo_minor if sn else 0) / 100.0, 2),
                "prop_inr": round((sn.prop_minor if sn else 0) / 100.0, 2),
                "lifo_inr": round((sn.lifo_minor if sn else 0) / 100.0, 2),
                "floor_inr": round((sn.floor_minor if sn else 0) / 100.0, 2),
                "ceiling_inr": round((sn.ceiling_minor if sn else 0) / 100.0, 2),
                "band_inr": round((sn.band_minor if sn else 0) / 100.0, 2),
            }
        )

    conservation = {
        name: {
            "seed_inr": round(rep.seed_amount_minor / 100.0, 2),
            "tracked_inr": round(rep.in_tracked_accounts_minor / 100.0, 2),
            "dissipated_inr": round(rep.dissipated_offramps_minor / 100.0, 2),
            "is_exact": rep.is_exact,
        }
        for name, rep in tracer.conservation_reports().items()
    }

    # Simulate selected policy with hash-chained audit trail.
    audit = AuditLog()
    sim_res = simulate_case(case, policy, audit_log=audit)
    ok, bad_idx = audit.verify_integrity()
    hold_history = [
        {
            "decision_id": r.decision_id,
            "account_id": r.account_id,
            "event_id": r.event_id,
            "decided_at": r.decided_at.isoformat(),
            "action": r.action.value,
            "prev_hold_inr": round(r.prev_hold_minor / 100.0, 2),
            "new_hold_inr": round(r.new_hold_minor / 100.0, 2),
            "reason_code": r.reason_code,
            "reason_detail": r.reason_detail,
            "policy_version": r.policy_version,
            "entry_hash_short": r.entry_hash[:12],
        }
        for r in audit.records
    ]

    wf_target = snapshots[0].account_id if snapshots else next(iter(case.accounts))
    workflow = _build_workflow_preview(case.case_id, wf_target, case.seed_tx_id, complaint_ts or last_ts)

    return {
        "case": {
            "family": case.family,
            "case_id": case.case_id,
            "seed_tx_id": case.seed_tx_id,
            "seed_inr": round(case.seed_amount_minor / 100.0, 2),
            "complaint_lag_minutes": lag_minutes,
            "policy_name": policy_name,
            "notes": case.notes,
        },
        "trail": {"nodes": nodes, "edges": edges, "conservation": conservation},
        "simulation": asdict(sim_res),
        "audit_integrity": {"is_valid": ok, "first_broken_index": bad_idx, "n_records": len(hold_history)},
        "hold_history": hold_history,
        "workflow": workflow,
    }


def compare_policies(
    family: str,
    *,
    lag_minutes: int = 30,
    include_customer_reply: bool = True,
) -> dict[str, Any]:
    if family not in SCENARIO_FAMILIES:
        raise KeyError(f"Unknown scenario family {family!r}")
    case = generate_scenario(
        family,
        complaint_lag=timedelta(minutes=lag_minutes),
        seed=42,
        include_customer_reply=(include_customer_reply and family == "innocent_merchant"),
    )
    rows = []
    for pname in POLICY_REGISTRY:
        res = simulate_case(case, build_policy(pname))
        rows.append(
            {
                "policy_name": pname,
                "intercept_pct": round(res.intercept_pct, 2),
                "intercepted_inr": round(res.intercepted_minor / 100.0, 2),
                "escaped_offramp_inr": round(res.escaped_offramp_minor / 100.0, 2),
                "innocent_inr_days": round(res.innocent_inr_days, 1),
                "wrong_hold_accounts": res.wrong_hold_accounts,
                "decision_latency_min": (
                    round(res.decision_latency_min, 2) if res.decision_latency_min is not None else None
                ),
                "hold_changes": res.hold_changes,
                "escalations": res.escalations,
            }
        )
    return {
        "family": family,
        "case_id": case.case_id,
        "seed_inr": round(case.seed_amount_minor / 100.0, 2),
        "complaint_lag_minutes": lag_minutes,
        "policies": rows,
    }


def load_benchmark_reports() -> dict[str, Any]:
    out: dict[str, Any] = {}
    p2 = REPORTS_DIR / "phase2_val_metrics.json"
    p4 = REPORTS_DIR / "phase4_policy_benchmark.json"
    p7 = REPORTS_DIR / "phase7_final_test_metrics.json"
    if p2.exists():
        out["phase2_ml_val"] = json.loads(p2.read_text(encoding="utf-8"))
    if p4.exists():
        out["phase4_policy_benchmark"] = json.loads(p4.read_text(encoding="utf-8"))
    if p7.exists():
        out["phase7_final_test"] = json.loads(p7.read_text(encoding="utf-8"))
    return out
