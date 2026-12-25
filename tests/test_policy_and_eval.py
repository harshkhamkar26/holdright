"""Unit tests for HoldRight policy, hash-chained AuditLog, capacity queue & simulator."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

from holdright.eval import evaluate_workload, generate_mixed_workload, simulate_case
from holdright.ingestion import generate_scenario
from holdright.policy import (
    AnalystCapacityQueue,
    AuditLog,
    BaselineStaticPolicy,
    HoldAction,
    HoldRightPolicy,
    OracleHindsightPolicy,
)
from holdright.tracing import TraceSnapshot

T0 = datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc)


def test_audit_log_hash_chain_and_tamper_detection() -> None:
    log = AuditLog()
    log.append(
        case_id="C1",
        account_id="A1",
        event_id="E1",
        decided_at=T0,
        action=HoldAction.INIT_HOLD,
        prev_hold_minor=0,
        new_hold_minor=500000,
        reason_code="TEST",
        reason_detail="init",
        policy_version="v1",
    )
    log.append(
        case_id="C1",
        account_id="A1",
        event_id="E2",
        decided_at=T0 + timedelta(minutes=5),
        action=HoldAction.INCREASE,
        prev_hold_minor=500000,
        new_hold_minor=750000,
        reason_code="TEST",
        reason_detail="inc",
        policy_version="v1",
    )
    assert log.verify_integrity() == (True, None)

    # Tamper with record 0 amount and confirm chain catches index 0.
    bad = replace(log._records[0], new_hold_minor=499999)
    log._records[0] = bad
    assert log.verify_integrity() == (False, 0)


def test_hysteresis_suppresses_tiny_hold_churn() -> None:
    policy = HoldRightPolicy(delta_min_minor=50_000)  # INR 500
    snap = TraceSnapshot.build(
        snapshot_id="S1",
        case_id="C1",
        event_id="E1",
        account_id="M1",
        as_of_time=T0,
        balance_minor=5_000_000,
        fifo_minor=1_000_000,
        lifo_minor=2_000_000,
        prop_minor=1_500_000,
    )
    out = policy.decide(
        snap,
        risk_prob=0.5,
        current_hold_minor=1_650_000,  # target ~1,666,667 -> delta < 50,000
        c_fp=1.0,
        c_fn=2.0,
        is_init=False,
    )
    assert out.action == HoldAction.MAINTAIN
    assert out.reason_code == "WITHIN_HYSTERESIS"


def test_analyst_capacity_queue_prioritizes_and_expires() -> None:
    q = AnalystCapacityQueue(daily_capacity=1, expiry_window=timedelta(hours=2))
    q.enqueue(case_id="LOW", account_id="A", enqueued_at=T0, value_at_risk_minor=100, risk_prob=0.5)
    q.enqueue(case_id="HIGH", account_id="B", enqueued_at=T0, value_at_risk_minor=10000, risk_prob=0.9)
    reviewed = q.process_until(T0 + timedelta(minutes=10))
    assert reviewed == [("HIGH", "B")]
    # Advance past expiry window -> LOW expires.
    q.process_until(T0 + timedelta(hours=3))
    rep = q.finalize()
    assert rep.reviewed == 1
    assert rep.expired == 1
    assert rep.expiry_rate == 0.5


def test_full_freeze_massively_overholds_innocent_merchant() -> None:
    case = generate_scenario(
        "innocent_merchant",
        complaint_lag=timedelta(minutes=30),
        seed=7,
        include_customer_reply=True,
    )
    r_full = simulate_case(case, BaselineStaticPolicy("full_freeze"))
    r_hr = simulate_case(case, HoldRightPolicy())
    assert r_full.innocent_inr_days > 1_000_000.0  # > INR 10L-days!
    assert r_hr.innocent_inr_days < r_full.innocent_inr_days * 0.05
    assert r_hr.audit_ok is True


def test_hold_gaming_2027_exposes_start_low_zero_hold() -> None:
    case = generate_scenario("hold_gaming_2027", complaint_lag=timedelta(minutes=10), seed=1)
    r_low = simulate_case(case, HoldRightPolicy(policy_name="hr_low", alpha_init=0.0))
    r_ceil = simulate_case(case, BaselineStaticPolicy("onetime_ceiling"))
    # Pure consensus floor is 0 on hold_gaming_2027 -> start-low intercepts 0%.
    assert r_low.intercepted_minor == 0
    assert r_ceil.intercepted_minor > 0


def test_evaluation_is_deterministic() -> None:
    cases = generate_mixed_workload(complaint_lag=timedelta(minutes=30), n_seeds=2)
    a1, _ = evaluate_workload(cases, HoldRightPolicy())
    a2, _ = evaluate_workload(cases, HoldRightPolicy())
    assert a1 == a2
    ao, _ = evaluate_workload(cases, OracleHindsightPolicy())
    assert ao.total_wrong_hold_accounts == 0
