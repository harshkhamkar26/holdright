"""Finite analyst-capacity review queue (operational bottleneck model, cf. PixSim)."""

from __future__ import annotations

import heapq
from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(order=True, slots=True)
class _QueueItem:
    neg_priority: float
    enqueued_at: datetime
    case_id: str
    account_id: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class QueueReport:
    daily_capacity: int
    total_enqueued: int
    reviewed: int
    expired: int
    expiry_rate: float


class AnalystCapacityQueue:
    """Simulates a shift-capped analyst queue prioritizing highest disputed value-at-risk."""

    def __init__(
        self,
        *,
        daily_capacity: int = 15,
        expiry_window: timedelta = timedelta(hours=24),
    ) -> None:
        if daily_capacity < 0:
            raise ValueError("daily_capacity must be >= 0")
        self.daily_capacity = daily_capacity
        self.expiry_window = expiry_window
        self._heap: list[_QueueItem] = []
        self._total_enqueued = 0
        self._reviewed = 0
        self._expired = 0
        self._reviewed_today: dict[object, int] = {}

    def enqueue(
        self,
        *,
        case_id: str,
        account_id: str,
        enqueued_at: datetime,
        value_at_risk_minor: int,
        risk_prob: float,
    ) -> None:
        priority = float(value_at_risk_minor) * max(risk_prob, 0.05)
        self._total_enqueued += 1
        heapq.heappush(
            self._heap,
            _QueueItem(
                neg_priority=-priority,
                enqueued_at=enqueued_at,
                case_id=case_id,
                account_id=account_id,
                expires_at=enqueued_at + self.expiry_window,
            ),
        )

    def process_until(self, now: datetime) -> list[tuple[str, str]]:
        """Expire stale alerts and review highest-priority items within daily capacity."""
        reviewed_now: list[tuple[str, str]] = []
        day_key = now.date()
        remaining_heap: list[_QueueItem] = []

        while self._heap:
            item = heapq.heappop(self._heap)
            if item.expires_at < now:
                self._expired += 1
                continue
            used = self._reviewed_today.get(day_key, 0)
            if used < self.daily_capacity:
                self._reviewed_today[day_key] = used + 1
                self._reviewed += 1
                reviewed_now.append((item.case_id, item.account_id))
            else:
                remaining_heap.append(item)

        self._heap = remaining_heap
        heapq.heapify(self._heap)
        return reviewed_now

    def finalize(self) -> QueueReport:
        """Mark any leftover unreviewed alerts at simulation end as expired if capacity full."""
        leftover = len(self._heap)
        self._expired += leftover
        self._heap.clear()
        rate = float(self._expired / self._total_enqueued) if self._total_enqueued else 0.0
        return QueueReport(
            daily_capacity=self.daily_capacity,
            total_enqueued=self._total_enqueued,
            reviewed=self._reviewed,
            expired=self._expired,
            expiry_rate=rate,
        )
