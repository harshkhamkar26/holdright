"""Hold decision records and append-only SHA-256 hash-chained audit log."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

GENESIS_HASH = "0" * 64


class HoldAction(str, Enum):
    INIT_HOLD = "INIT_HOLD"
    INCREASE = "INCREASE"
    REDUCE = "REDUCE"
    MAINTAIN = "MAINTAIN"
    RELEASE = "RELEASE"
    ESCALATE = "ESCALATE"


@dataclass(frozen=True, slots=True)
class HoldDecisionRecord:
    """Immutable, hash-chained audit record for every hold state transition."""

    decision_id: str
    case_id: str
    account_id: str
    event_id: str
    decided_at: datetime
    action: HoldAction
    prev_hold_minor: int
    new_hold_minor: int
    reason_code: str
    reason_detail: str
    policy_version: str
    prev_hash: str
    entry_hash: str

    @staticmethod
    def compute_hash(
        *,
        decision_id: str,
        case_id: str,
        account_id: str,
        event_id: str,
        decided_at: datetime,
        action: HoldAction,
        prev_hold_minor: int,
        new_hold_minor: int,
        reason_code: str,
        reason_detail: str,
        policy_version: str,
        prev_hash: str,
    ) -> str:
        payload = (
            f"{decision_id}|{case_id}|{account_id}|{event_id}|{decided_at.isoformat()}|"
            f"{action.value}|{prev_hold_minor}|{new_hold_minor}|{reason_code}|"
            f"{reason_detail}|{policy_version}|{prev_hash}"
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class AuditLog:
    """Append-only hash-chained ledger of hold decisions."""

    def __init__(self) -> None:
        self._records: list[HoldDecisionRecord] = []

    @property
    def records(self) -> tuple[HoldDecisionRecord, ...]:
        return tuple(self._records)

    def append(
        self,
        *,
        case_id: str,
        account_id: str,
        event_id: str,
        decided_at: datetime,
        action: HoldAction,
        prev_hold_minor: int,
        new_hold_minor: int,
        reason_code: str,
        reason_detail: str,
        policy_version: str,
    ) -> HoldDecisionRecord:
        idx = len(self._records)
        decision_id = f"HD-{case_id}-{idx:05d}"
        prev_hash = self._records[-1].entry_hash if self._records else GENESIS_HASH
        entry_hash = HoldDecisionRecord.compute_hash(
            decision_id=decision_id,
            case_id=case_id,
            account_id=account_id,
            event_id=event_id,
            decided_at=decided_at,
            action=action,
            prev_hold_minor=prev_hold_minor,
            new_hold_minor=new_hold_minor,
            reason_code=reason_code,
            reason_detail=reason_detail,
            policy_version=policy_version,
            prev_hash=prev_hash,
        )
        rec = HoldDecisionRecord(
            decision_id=decision_id,
            case_id=case_id,
            account_id=account_id,
            event_id=event_id,
            decided_at=decided_at,
            action=action,
            prev_hold_minor=prev_hold_minor,
            new_hold_minor=new_hold_minor,
            reason_code=reason_code,
            reason_detail=reason_detail,
            policy_version=policy_version,
            prev_hash=prev_hash,
            entry_hash=entry_hash,
        )
        self._records.append(rec)
        return rec

    def verify_integrity(self) -> tuple[bool, int | None]:
        """Recompute full hash chain. Returns `(True, None)` or `(False, first_bad_idx)`."""
        expected_prev = GENESIS_HASH
        for i, rec in enumerate(self._records):
            if rec.prev_hash != expected_prev:
                return False, i
            recomputed = HoldDecisionRecord.compute_hash(
                decision_id=rec.decision_id,
                case_id=rec.case_id,
                account_id=rec.account_id,
                event_id=rec.event_id,
                decided_at=rec.decided_at,
                action=rec.action,
                prev_hold_minor=rec.prev_hold_minor,
                new_hold_minor=rec.new_hold_minor,
                reason_code=rec.reason_code,
                reason_detail=rec.reason_detail,
                policy_version=rec.policy_version,
                prev_hash=rec.prev_hash,
            )
            if rec.entry_hash != recomputed:
                return False, i
            expected_prev = rec.entry_hash
        return True, None
