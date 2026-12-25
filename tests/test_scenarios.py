"""Tests for the 7 separately labelled HoldRight scam & 2027-2028 adversarial scenarios."""

from __future__ import annotations

from datetime import timedelta

import pytest

from holdright.domain import AccountArchetype, EventType, TransactionEvent
from holdright.ingestion import SCENARIO_FAMILIES, generate_all_scenarios, generate_scenario
from holdright.replay import EventTimeReplayEngine


def test_all_seven_scenarios_replay_without_overdraft() -> None:
    cases = generate_all_scenarios(complaint_lag=timedelta(minutes=30), seed=100)
    assert len(cases) == len(SCENARIO_FAMILIES) == 7

    for case in cases:
        balances = {k: v.initial_balance_minor for k, v in case.accounts.items()}
        engine = EventTimeReplayEngine(case.events)
        saw_complaint = False
        for ev, _ in engine.stream():
            if isinstance(ev.payload, TransactionEvent):
                tx = ev.payload
                balances[tx.from_account_id] -= tx.amount_paid_minor
                balances[tx.to_account_id] += tx.amount_received_minor
                assert balances[tx.from_account_id] >= 0, (
                    f"Overdraft in {case.family} tx={tx.tx_id}"
                )
            elif ev.event_type == EventType.COMPLAINT_REPORTED:
                saw_complaint = True
        assert saw_complaint, f"Missing complaint event in {case.family}"


def test_innocent_merchant_is_labelled_clean_with_explanation_option() -> None:
    case = generate_scenario(
        "innocent_merchant",
        complaint_lag=timedelta(minutes=20),
        seed=7,
        include_customer_reply=True,
    )
    assert case.accounts["ACCT-SHOP"].archetype == AccountArchetype.MERCHANT
    shop_lbl = next(lbl for lbl in case.labels if lbl.entity_id == "ACCT-SHOP")
    assert shop_lbl.is_illicit is False
    ev_types = {ev.event_type for ev in case.events}
    assert EventType.CUSTOMER_EXPLANATION in ev_types


def test_hold_gaming_2027_creates_exact_half_and_half_commingling() -> None:
    case = generate_scenario("hold_gaming_2027", complaint_lag=timedelta(minutes=10), seed=1)
    txs = [ev.payload for ev in case.events if isinstance(ev.payload, TransactionEvent)]
    assert len(txs) == 3
    # Equal inflow (50k dirty + 50k clean) followed by 50k withdrawal.
    assert txs[0].amount_paid_minor == txs[1].amount_paid_minor == txs[2].amount_paid_minor


def test_deepfake_app_drains_before_complaint_arrives() -> None:
    case = generate_scenario("deepfake_app_fast_drain", complaint_lag=timedelta(minutes=15))
    engine = EventTimeReplayEngine(case.events)
    order = [ev.event_type for ev, _ in engine.stream()]
    assert order == [
        EventType.TRANSACTION,
        EventType.TRANSACTION,
        EventType.TRANSACTION,
        EventType.COMPLAINT_REPORTED,
    ]


def test_unknown_scenario_raises() -> None:
    with pytest.raises(ValueError, match="Unknown scenario family"):
        generate_scenario("nonexistent_family")
