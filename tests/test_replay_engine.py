"""Anti-leakage, ordering, and reporting-lag tests for EventTimeReplayEngine."""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone

import pytest

from holdright.domain import (
    DatasetSource,
    EventType,
    ReplayEvent,
    TransactionEvent,
)
from holdright.replay import EventTimeReplayEngine, apply_reporting_lag

T0 = datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc)


def _mk_tx(tx_id: str, minutes: int, src: str, dst: str, amount: int) -> TransactionEvent:
    ts = T0 + timedelta(minutes=minutes)
    return TransactionEvent(
        tx_id=tx_id,
        event_time=ts,
        visible_time=ts,
        from_account_id=src,
        to_account_id=dst,
        amount_paid_minor=amount,
        payment_currency="INR",
        amount_received_minor=amount,
        receiving_currency="INR",
        channel="INSTANT_P2P",
        source=DatasetSource.HOLDRIGHT_SCENARIO,
    )


def test_unsorted_inputs_are_reordered_stably_and_counted() -> None:
    tx_late = _mk_tx("TX-20", 20, "B", "C", 5000)
    tx_early = _mk_tx("TX-00", 0, "A", "B", 10000)
    tx_mid_b = _mk_tx("TX-10-B", 10, "B", "D", 1000)
    tx_mid_a = _mk_tx("TX-10-A", 10, "A", "C", 2000)

    engine = EventTimeReplayEngine(
        [ReplayEvent.from_transaction(t) for t in [tx_late, tx_early, tx_mid_b, tx_mid_a]]
    )
    assert engine.stats.reordered_count == 2

    ids = [ev.event_id for ev, _ in engine.stream()]
    assert ids == ["TX-00", "TX-10-A", "TX-10-B", "TX-20"]


def test_duplicate_event_ids_rejected() -> None:
    tx = _mk_tx("TX-DUP", 0, "A", "B", 100)
    with pytest.raises(ValueError, match="Duplicate event_id"):
        EventTimeReplayEngine([ReplayEvent.from_transaction(tx), ReplayEvent.from_transaction(tx)])


def test_reporting_lag_emits_evidence_after_settlement_at_same_ts() -> None:
    tx = _mk_tx("TX-1", 0, "V", "M", 10000)
    cmp_zero_lag = apply_reporting_lag(tx, timedelta(0), "C1")
    cmp_30m = apply_reporting_lag(tx, timedelta(minutes=30), "C2")
    tx_mid = _mk_tx("TX-2", 10, "M", "OFF", 9000)

    engine = EventTimeReplayEngine(
        [
            ReplayEvent.from_evidence(cmp_30m),
            ReplayEvent.from_evidence(cmp_zero_lag),
            ReplayEvent.from_transaction(tx_mid),
            ReplayEvent.from_transaction(tx),
        ]
    )
    emitted = [(ev.event_id, ev.event_type) for ev, _ in engine.stream()]
    assert emitted == [
        ("TX-1", EventType.TRANSACTION),
        ("CMP-C1-TX-1", EventType.COMPLAINT_REPORTED),
        ("TX-2", EventType.TRANSACTION),
        ("CMP-C2-TX-1", EventType.COMPLAINT_REPORTED),
    ]


def _replay_digest(events: list[ReplayEvent], cutoff: datetime) -> str:
    """Run replay up to `cutoff` with a stateful balance consumer and hash outputs."""
    balances: dict[str, int] = {}
    hasher = hashlib.sha256()

    def consumer(ev: ReplayEvent, ctx) -> None:
        assert ev.visible_time <= cutoff
        if isinstance(ev.payload, TransactionEvent):
            tx = ev.payload
            balances[tx.from_account_id] = balances.get(tx.from_account_id, 0) - tx.amount_paid_minor
            balances[tx.to_account_id] = balances.get(tx.to_account_id, 0) + tx.amount_received_minor
        line = (
            f"{ctx.seq_index}|{ev.visible_time.isoformat()}|{ev.event_id}|"
            f"{ctx.tx_seen}|{ctx.evidence_seen}|{sorted(balances.items())}\n"
        )
        hasher.update(line.encode("utf-8"))

    engine = EventTimeReplayEngine(events)
    engine.run(consumer, until_time=cutoff)
    return hasher.hexdigest()


def test_future_mutation_does_not_leak_into_past_state() -> None:
    """Mutating, adding, or deleting events after `cutoff` must produce identical prefix digest."""
    t_cut = T0 + timedelta(minutes=15)
    base_past = [
        ReplayEvent.from_transaction(_mk_tx("TX-1", 0, "V", "M1", 100000)),
        ReplayEvent.from_transaction(_mk_tx("TX-2", 5, "M1", "M2", 80000)),
        ReplayEvent.from_transaction(_mk_tx("TX-3", 15, "M2", "M3", 60000)),
    ]
    future_a = [
        ReplayEvent.from_transaction(_mk_tx("TX-4", 16, "M3", "OFF", 50000)),
    ]
    future_b = [
        ReplayEvent.from_transaction(_mk_tx("TX-4-ALT", 16, "M3", "MERCHANT", 99999999)),
        ReplayEvent.from_transaction(_mk_tx("TX-5-ALT", 25, "MERCHANT", "X", 12345)),
    ]

    assert _replay_digest(base_past + future_a, t_cut) == _replay_digest(base_past + future_b, t_cut)
    assert _replay_digest(base_past + future_a, t_cut) == _replay_digest(base_past, t_cut)
