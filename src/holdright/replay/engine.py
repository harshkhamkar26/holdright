"""Strict causal event-time replay engine with zero future visibility."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from holdright.domain import EventType, EvidenceEvent, ReplayEvent, TransactionEvent


def apply_reporting_lag(tx: TransactionEvent, lag: timedelta, case_id: str) -> EvidenceEvent:
    """Create a complaint evidence event arriving `lag` after a transaction."""
    if lag < timedelta(0):
        raise ValueError("reporting lag cannot be negative")
    return EvidenceEvent(
        event_id=f"CMP-{case_id}-{tx.tx_id}",
        event_type=EventType.COMPLAINT_REPORTED,
        event_time=tx.event_time,
        visible_time=tx.event_time + lag,
        case_id=case_id,
        account_id=tx.from_account_id,
        seed_tx_id=tx.tx_id,
        amount_minor=tx.amount_paid_minor,
    )


@dataclass(frozen=True, slots=True)
class ReplayStats:
    total_input_events: int
    total_emitted_events: int
    reordered_count: int
    start_time: datetime | None
    end_time: datetime | None


@dataclass(slots=True)
class ReplayContext:
    """Read-only causal view handed to consumers on every step.

    Exposes only `as_of_time` and counts of already-processed events — never
    the remaining event buffer or future timestamps.
    """

    as_of_time: datetime
    seq_index: int
    tx_seen: int
    evidence_seen: int
    _seen_ids: set[str] = field(default_factory=set, repr=False)

    def has_seen(self, event_id: str) -> bool:
        return event_id in self._seen_ids


class EventTimeReplayEngine:
    """Replays TransactionEvent and EvidenceEvent items strictly by visible_time.

    Design guarantees:
    1. Stable chronological sort on `(visible_time, sort_priority, event_id)`.
    2. Consumers receive one immutable `ReplayEvent` at a time and cannot read ahead.
    3. Re-running with all events after `cutoff` mutated or removed produces the
       exact same sequence of `(ReplayEvent, ReplayContext)` pairs for `visible_time <= cutoff`.
    4. Detects and counts out-of-order inputs (such as raw IBM HI-Small rows).
    """

    def __init__(self, events: Iterable[ReplayEvent]) -> None:
        raw = list(events)
        reordered = 0
        prev_key: tuple[datetime, int, str] | None = None
        for ev in raw:
            key = ev.sort_key()
            if prev_key is not None and key < prev_key:
                reordered += 1
            prev_key = key

        raw.sort(key=lambda e: e.sort_key())

        seen_check: set[str] = set()
        for ev in raw:
            if ev.event_id in seen_check:
                raise ValueError(f"Duplicate event_id in replay stream: {ev.event_id!r}")
            seen_check.add(ev.event_id)

        self._sorted_events: tuple[ReplayEvent, ...] = tuple(raw)
        self._reordered_count = reordered

    @property
    def stats(self) -> ReplayStats:
        if not self._sorted_events:
            return ReplayStats(0, 0, 0, None, None)
        return ReplayStats(
            total_input_events=len(self._sorted_events),
            total_emitted_events=len(self._sorted_events),
            reordered_count=self._reordered_count,
            start_time=self._sorted_events[0].visible_time,
            end_time=self._sorted_events[-1].visible_time,
        )

    def stream(
        self,
        *,
        until_time: datetime | None = None,
    ) -> Iterator[tuple[ReplayEvent, ReplayContext]]:
        """Yield `(event, causal_context)` strictly in causal order up to `until_time`."""
        tx_seen = 0
        ev_seen = 0
        seen_ids: set[str] = set()

        for seq_index, event in enumerate(self._sorted_events):
            if until_time is not None and event.visible_time > until_time:
                break
            if event.event_type == EventType.TRANSACTION:
                tx_seen += 1
            else:
                ev_seen += 1
            seen_ids.add(event.event_id)
            ctx = ReplayContext(
                as_of_time=event.visible_time,
                seq_index=seq_index,
                tx_seen=tx_seen,
                evidence_seen=ev_seen,
                _seen_ids=seen_ids,
            )
            yield event, ctx

    def run(
        self,
        consumer: Callable[[ReplayEvent, ReplayContext], None],
        *,
        until_time: datetime | None = None,
    ) -> ReplayStats:
        """Push events one by one into `consumer` without exposing the future buffer."""
        emitted = 0
        first_ts: datetime | None = None
        last_ts: datetime | None = None
        for event, ctx in self.stream(until_time=until_time):
            if first_ts is None:
                first_ts = event.visible_time
            last_ts = event.visible_time
            consumer(event, ctx)
            emitted += 1
        return ReplayStats(
            total_input_events=len(self._sorted_events),
            total_emitted_events=emitted,
            reordered_count=self._reordered_count,
            start_time=first_ts,
            end_time=last_ts,
        )
