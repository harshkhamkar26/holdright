"""Immutable snapshots and conservation reports for multi-rule taint tracing."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class TraceSnapshot:
    """Simultaneous multi-rule taint bounds for one account at `as_of_time`."""

    snapshot_id: str
    case_id: str
    event_id: str
    account_id: str
    as_of_time: datetime
    balance_minor: int
    fifo_minor: int
    lifo_minor: int
    prop_minor: int
    floor_minor: int
    ceiling_minor: int
    band_minor: int
    is_offramp: bool = False

    @classmethod
    def build(
        cls,
        *,
        snapshot_id: str,
        case_id: str,
        event_id: str,
        account_id: str,
        as_of_time: datetime,
        balance_minor: int,
        fifo_minor: int,
        lifo_minor: int,
        prop_minor: int,
        is_offramp: bool = False,
    ) -> TraceSnapshot:
        floor_v = min(fifo_minor, lifo_minor, prop_minor)
        ceil_v = max(fifo_minor, lifo_minor, prop_minor)
        return cls(
            snapshot_id=snapshot_id,
            case_id=case_id,
            event_id=event_id,
            account_id=account_id,
            as_of_time=as_of_time,
            balance_minor=balance_minor,
            fifo_minor=fifo_minor,
            lifo_minor=lifo_minor,
            prop_minor=prop_minor,
            floor_minor=floor_v,
            ceiling_minor=ceil_v,
            band_minor=ceil_v - floor_v,
            is_offramp=is_offramp,
        )


@dataclass(frozen=True, slots=True)
class ConservationReport:
    """Exact integer minor-unit reconciliation for a single tracing rule."""

    rule_name: str
    seed_amount_minor: int
    in_tracked_accounts_minor: int
    dissipated_offramps_minor: int
    is_exact: bool

    @property
    def total_accounted_minor(self) -> int:
        return self.in_tracked_accounts_minor + self.dissipated_offramps_minor
