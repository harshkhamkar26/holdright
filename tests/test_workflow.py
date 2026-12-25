"""Boundary-day, maker-checker, legal-freeze, grievance & illegal-transition tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from holdright.workflow import (
    ApproverRole,
    CaseStatus,
    CaseWorkflowConfig,
    CaseWorkflowEngine,
    InvalidTransitionError,
)

T0 = datetime(2027, 7, 1, 10, 0, tzinfo=timezone.utc)


def _active_case(engine: CaseWorkflowEngine):
    c = engine.create_case(
        case_id="C1", account_id="ACCT-1", seed_tx_id="TX-1", maker_id="ANALYST-A", created_at=T0
    )
    engine.submit_for_approval(c, now=T0, proposed_hold_minor=500000, event_id="SUB-1")
    engine.approve_and_place_hold(
        c,
        approver_id="OFFICER-B",
        approver_role=ApproverRole.SENIOR_OFFICER,
        hold_amount_minor=500000,
        now=T0,
        event_id="APP-1",
    )
    return c


def test_maker_checker_and_role_authority_enforced() -> None:
    eng = CaseWorkflowEngine()
    c = eng.create_case(
        case_id="C-MC", account_id="A", seed_tx_id="T", maker_id="USER-1", created_at=T0
    )
    eng.submit_for_approval(c, now=T0, proposed_hold_minor=1000, event_id="S1")

    with pytest.raises(PermissionError, match="self-approve"):
        eng.approve_and_place_hold(
            c,
            approver_id="USER-1",
            approver_role=ApproverRole.SENIOR_OFFICER,
            hold_amount_minor=1000,
            now=T0,
            event_id="A1",
        )
    with pytest.raises(PermissionError, match="Insufficient authority"):
        eng.approve_and_place_hold(
            c,
            approver_id="USER-2",
            approver_role=ApproverRole.ANALYST,
            hold_amount_minor=1000,
            now=T0,
            event_id="A2",
        )


def test_customer_reply_satisfied_releases_and_sets_5yr_retention() -> None:
    eng = CaseWorkflowEngine()
    c = _active_case(eng)
    assert c.retain_until == T0.replace(year=2032)

    eng.record_customer_reply(
        c, now=T0 + timedelta(days=3), event_id="R1", summary="Invoice uploaded"
    )
    assert c.status == CaseStatus.CUSTOMER_REVIEW
    eng.complete_bank_review(
        c, satisfied=True, now=T0 + timedelta(days=6), event_id="BR1", note="Verified genuine"
    )
    assert c.status == CaseStatus.RELEASED
    assert c.hold_amount_minor == 0
    assert eng.audit.verify_integrity() == (True, None)


def test_day7_no_reply_day30_wait_and_day31_auto_release() -> None:
    eng = CaseWorkflowEngine()
    c = _active_case(eng)

    # Exactly day 7 (inclusive) does NOT escalate yet.
    assert eng.advance_timers(c, now=T0 + timedelta(days=7)) == []
    assert c.status == CaseStatus.ACTIVE_HOLD

    # Just past day 7 => ESCALATED_LEA.
    t_esc = T0 + timedelta(days=7, seconds=1)
    assert eng.advance_timers(c, now=t_esc) == [CaseStatus.ESCALATED_LEA]
    assert c.status == CaseStatus.ESCALATED_LEA

    # Exactly 30 days after referral => still held.
    assert eng.advance_timers(c, now=t_esc + timedelta(days=30)) == []
    assert c.status == CaseStatus.ESCALATED_LEA

    # Day 31 => AUTO_RELEASE_EDD -> complete EDD -> RELEASED.
    assert eng.advance_timers(c, now=t_esc + timedelta(days=30, seconds=1)) == [
        CaseStatus.AUTO_RELEASE_EDD
    ]
    eng.complete_edd_release(
        c, now=t_esc + timedelta(days=31), event_id="EDD-1", edd_note="EDD cleared"
    )
    assert c.status == CaseStatus.RELEASED
    assert c.hold_amount_minor == 0


def test_lea_directive_blocks_day31_auto_release() -> None:
    eng = CaseWorkflowEngine()
    c = _active_case(eng)
    eng.advance_timers(c, now=T0 + timedelta(days=8))
    eng.record_lea_directive(
        c, now=T0 + timedelta(days=20), event_id="LEA-1", directive_ref="BNSS-DIR-001"
    )
    assert c.status == CaseStatus.LEGAL_FREEZE
    assert eng.advance_timers(c, now=T0 + timedelta(days=60)) == []
    assert c.status == CaseStatus.LEGAL_FREEZE
    eng.close_restored(c, now=T0 + timedelta(days=90), event_id="CL-1", note="Court order closed")
    assert c.status == CaseStatus.CLOSED_RESTORED


def test_configurable_hold_date_anchor() -> None:
    eng = CaseWorkflowEngine(config=CaseWorkflowConfig(lea_timer_anchor="hold_date"))
    c = _active_case(eng)
    eng.advance_timers(c, now=T0 + timedelta(days=8))
    assert c.lea_expiry_due_at == T0 + timedelta(days=30)


def test_illegal_transitions_and_grievance_sla() -> None:
    eng = CaseWorkflowEngine()
    c = eng.create_case(
        case_id="C-ILL", account_id="A", seed_tx_id="T", maker_id="M", created_at=T0
    )
    with pytest.raises(InvalidTransitionError):
        eng.approve_and_place_hold(
            c,
            approver_id="OFF",
            approver_role=ApproverRole.SENIOR_OFFICER,
            hold_amount_minor=100,
            now=T0,
            event_id="BAD",
        )
    eng.dismiss(c, now=T0, event_id="DIS", reason="False alert")
    with pytest.raises(InvalidTransitionError):
        eng.record_customer_reply(c, now=T0, event_id="BAD2", summary="Too late")

    ticket = eng.open_grievance(c, ticket_id="GRV-1", opened_at=T0)
    assert ticket.is_overdue(T0 + timedelta(days=30)) is False
    assert ticket.is_overdue(T0 + timedelta(days=30, seconds=1)) is True
