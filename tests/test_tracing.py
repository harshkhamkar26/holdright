"""Exact conservation, commingled rule divergence, fuzz & anti-leakage tracing tests."""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

import pytest

from holdright.domain import (
    Account,
    AccountArchetype,
    DatasetSource,
    EventType,
    ReplayEvent,
    TransactionEvent,
    to_minor_units,
)
from holdright.ingestion import generate_all_scenarios, generate_scenario
from holdright.replay import EventTimeReplayEngine
from holdright.tracing import FIFOTracer, LIFOTracer, MultiRuleTracer, ProportionalTracer

T0 = datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc)


def _tx(tx_id: str, minutes: int, src: str, dst: str, amount_minor: int) -> TransactionEvent:
    ts = T0 + timedelta(minutes=minutes)
    return TransactionEvent(
        tx_id=tx_id,
        event_time=ts,
        visible_time=ts,
        from_account_id=src,
        to_account_id=dst,
        amount_paid_minor=amount_minor,
        payment_currency="INR",
        amount_received_minor=amount_minor,
        receiving_currency="INR",
        channel="INSTANT_P2P",
        source=DatasetSource.HOLDRIGHT_SCENARIO,
    )


def test_hold_gaming_2027_exact_divergence_and_floor_collapse() -> None:
    case = generate_scenario("hold_gaming_2027", complaint_lag=timedelta(minutes=10), seed=1)
    tracer = MultiRuleTracer(case.case_id, accounts=case.accounts)
    engine = EventTimeReplayEngine(case.events)

    for ev, _ in engine.stream():
        if isinstance(ev.payload, TransactionEvent):
            tracer.observe_transaction(ev.payload)
        elif ev.event_type == EventType.COMPLAINT_REPORTED:
            tracer.activate_case(case.seed_tx_id)

    m01 = tracer.snapshot_account("ACCT-M01", event_id="END", as_of_time=T0 + timedelta(minutes=10))
    # T1: +50k dirty, T2: +50k clean, T3: -50k to offramp.
    # FIFO spends oldest (dirty) first => 0 tainted remains in M01.
    # LIFO spends newest (clean) first => 50k tainted remains in M01.
    # Proportional spends 50/50 => 25k tainted remains in M01.
    assert m01.fifo_minor == to_minor_units("0", "INR")
    assert m01.prop_minor == to_minor_units("25000", "INR")
    assert m01.lifo_minor == to_minor_units("50000", "INR")
    assert m01.floor_minor == 0
    assert m01.ceiling_minor == to_minor_units("50000", "INR")
    assert m01.band_minor == to_minor_units("50000", "INR")

    for rep in tracer.conservation_reports().values():
        assert rep.is_exact


def test_innocent_merchant_exact_math_checked() -> None:
    case = generate_scenario("innocent_merchant", complaint_lag=timedelta(minutes=20), seed=7)
    tracer = MultiRuleTracer(case.case_id, accounts=case.accounts)
    engine = EventTimeReplayEngine(case.events)
    for ev, _ in engine.stream():
        if isinstance(ev.payload, TransactionEvent):
            tracer.observe_transaction(ev.payload)
        elif ev.event_type == EventType.COMPLAINT_REPORTED:
            tracer.activate_case(case.seed_tx_id)

    shop = tracer.snapshot_account("ACCT-SHOP", event_id="END", as_of_time=T0 + timedelta(minutes=20))
    # M01 had 5,000 clean + 50,000 tainted = 55,000 total. Sends 4,000 to shop:
    # FIFO: 5k clean oldest -> 4k clean sent -> 0 tainted!
    # LIFO: 50k tainted newest -> 4k tainted sent -> 4,000.00 tainted!
    # Prop: floor(400000 * 5000000 / 5500000) = 363,636 paise = 3,636.36 INR!
    assert shop.balance_minor == to_minor_units("234000", "INR")
    assert shop.fifo_minor == 0
    assert shop.lifo_minor == to_minor_units("4000", "INR")
    assert shop.prop_minor == (400000 * 5000000) // 5500000
    assert shop.floor_minor == 0
    assert shop.ceiling_minor == to_minor_units("4000", "INR")


def test_all_seven_scenarios_exact_conservation() -> None:
    for case in generate_all_scenarios(complaint_lag=timedelta(minutes=30), seed=99):
        tracer = MultiRuleTracer(case.case_id, accounts=case.accounts)
        engine = EventTimeReplayEngine(case.events)
        for ev, _ in engine.stream():
            if isinstance(ev.payload, TransactionEvent):
                tracer.observe_transaction(ev.payload)
            elif ev.event_type == EventType.COMPLAINT_REPORTED:
                tracer.activate_case(case.seed_tx_id)
        for rule_name, rep in tracer.conservation_reports().items():
            assert rep.is_exact, f"Conservation failed in {case.family}/{rule_name}: {rep}"
            assert rep.seed_amount_minor == case.seed_amount_minor


def test_randomized_fuzz_conservation_with_splits_merges_and_cycles() -> None:
    for trial in range(100):
        rng = random.Random(1000 + trial)
        accts = {
            f"A{i}": Account(
                account_id=f"A{i}",
                bank_id=f"B{i}",
                initial_balance_minor=rng.randint(1000, 50000),
                archetype=(AccountArchetype.OFFRAMP_OPAQUE if i == 5 else AccountArchetype.MULE),
            )
            for i in range(6)
        }
        bal = {k: v.initial_balance_minor for k, v in accts.items()}
        seed_amt = rng.randint(500, bal["A0"])
        txs = [_tx("SEED", 0, "A0", "A1", seed_amt)]
        bal["A0"] -= seed_amt
        bal["A1"] += seed_amt

        for step in range(1, 35):
            candidates = [k for k, v in bal.items() if v > 0 and k != "A5"]
            if not candidates:
                break
            src = rng.choice(candidates)
            dst = rng.choice([k for k in bal if k != src])
            amt = rng.randint(1, bal[src])
            txs.append(_tx(f"T{step}", step, src, dst, amt))
            bal[src] -= amt
            bal[dst] += amt

        for cls in (FIFOTracer, LIFOTracer, ProportionalTracer):
            tr = cls(accounts=accts, strict_balances=True)
            for idx, tx in enumerate(txs):
                tr.apply_transfer(tx, is_seed=(idx == 0))
                rep = tr.check_conservation()
                assert rep.is_exact, f"Trial {trial} {cls.rule_name} step {idx}: {rep}"
                for k in accts:
                    assert 0 <= tr.tainted_balance(k) <= tr.balance(k)


def test_delayed_activation_does_not_leak_future_transfers() -> None:
    accts = {
        "V": Account("V", "B0", initial_balance_minor=100000),
        "M1": Account("M1", "B1", initial_balance_minor=10000),
        "M2": Account("M2", "B2", initial_balance_minor=0),
        "OFF": Account("OFF", "B3", initial_balance_minor=0, archetype=AccountArchetype.OFFRAMP_OPAQUE),
    }
    tx1 = _tx("TX1", 0, "V", "M1", 50000)
    tx2 = _tx("TX2", 5, "M1", "M2", 40000)
    tx3_future = _tx("TX3", 25, "M2", "OFF", 40000)

    def run_to_cutoff(txs: list[TransactionEvent]):
        tr = MultiRuleTracer("C1", accounts=accts)
        events = [ReplayEvent.from_transaction(t) for t in txs]
        engine = EventTimeReplayEngine(events)
        for ev, _ in engine.stream(until_time=T0 + timedelta(minutes=10)):
            assert isinstance(ev.payload, TransactionEvent)
            tr.observe_transaction(ev.payload)
        tr.activate_case("TX1")
        return [
            (s.account_id, s.fifo_minor, s.lifo_minor, s.prop_minor)
            for s in tr.snapshot_all_touched(event_id="CUT", as_of_time=T0 + timedelta(minutes=10))
        ]

    assert run_to_cutoff([tx1, tx2]) == run_to_cutoff([tx1, tx2, tx3_future])


def test_fx_mismatch_rejected_by_conservation_tracer() -> None:
    tr = ProportionalTracer(strict_balances=False)
    ts = T0
    fx_tx = TransactionEvent(
        tx_id="FX1",
        event_time=ts,
        visible_time=ts,
        from_account_id="A",
        to_account_id="B",
        amount_paid_minor=1000,
        payment_currency="USD",
        amount_received_minor=900,
        receiving_currency="EUR",
        channel="Wire",
        source=DatasetSource.IBM_AML_HI_SMALL,
        is_fx_mismatch=True,
    )
    with pytest.raises(ValueError, match="FX mismatch"):
        tr.apply_transfer(fx_tx)
