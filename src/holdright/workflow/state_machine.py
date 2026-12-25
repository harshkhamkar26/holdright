"""Case & debit-hold lifecycle state machine mapped to RBI/2026-27/311 excerpts.

DISCLAIMER:
HoldRight is a research prototype and does NOT claim RBI compliance.
Every timeline parameter is configurable so institutions can verify exact
clause triggers against the official paginated PDF from rbi.org.in.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum

from holdright.policy import AuditLog, HoldAction


class InvalidTransitionError(ValueError):
    """Raised when a workflow event violates legal case state transitions."""


class CaseStatus(str, Enum):
    ALERTED = "ALERTED"
    DISMISSED = "DISMISSED"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    ACTIVE_HOLD = "ACTIVE_HOLD"
    CUSTOMER_REVIEW = "CUSTOMER_REVIEW"
    ESCALATED_LEA = "ESCALATED_LEA"
    LEGAL_FREEZE = "LEGAL_FREEZE"
    AUTO_RELEASE_EDD = "AUTO_RELEASE_EDD"
    RELEASED = "RELEASED"
    CLOSED_RESTORED = "CLOSED_RESTORED"


class ApproverRole(str, Enum):
    ANALYST = "ANALYST"
    SENIOR_OFFICER = "SENIOR_OFFICER"
    NODAL_OFFICER = "NODAL_OFFICER"


@dataclass(frozen=True, slots=True)
class CaseWorkflowConfig:
    """Configurable timelines referencing RBI/2026-27/311 (27 Nov 2026; eff. 1 Jul 2027)."""

    customer_reply_days: int = 7
    bank_review_days: int = 7
    lea_wait_days: int = 30  # Release on day 31 if no statutory directive
    grievance_resolution_days: int = 30
    retention_years: int = 5  # Paragraph 50(1A) excerpt
    # Public excerpts vary slightly between reference date vs hold date; keep configurable.
    lea_timer_anchor: str = "police_reference"  # or "hold_date"

    def __post_init__(self) -> None:
        if self.lea_timer_anchor not in ("police_reference", "hold_date"):
            raise ValueError(f"Invalid lea_timer_anchor: {self.lea_timer_anchor!r}")


@dataclass(slots=True)
class GrievanceTicket:
    ticket_id: str
    case_id: str
    opened_at: datetime
    due_at: datetime
    assigned_role: ApproverRole = ApproverRole.NODAL_OFFICER
    resolved_at: datetime | None = None
    resolution_note: str = ""

    def is_overdue(self, now: datetime) -> bool:
        return self.resolved_at is None and now > self.due_at


@dataclass(slots=True)
class CaseRecord:
    case_id: str
    account_id: str
    seed_tx_id: str
    maker_id: str
    status: CaseStatus = CaseStatus.ALERTED
    hold_amount_minor: int = 0
    approver_id: str | None = None
    approver_role: ApproverRole | None = None
    hold_placed_at: datetime | None = None
    notice_sent_at: datetime | None = None
    customer_reply_due_at: datetime | None = None
    customer_replied_at: datetime | None = None
    bank_review_due_at: datetime | None = None
    lea_escalated_at: datetime | None = None
    lea_expiry_due_at: datetime | None = None
    released_at: datetime | None = None
    retain_until: datetime | None = None
    history: list[tuple[datetime, CaseStatus, str]] = field(default_factory=list)
    grievances: list[GrievanceTicket] = field(default_factory=list)


def _add_years(dt: datetime, years: int) -> datetime:
    try:
        return dt.replace(year=dt.year + years)
    except ValueError:
        # Handle Feb 29 -> Feb 28 cleanly
        return dt.replace(year=dt.year + years, day=28)


class CaseWorkflowEngine:
    """Enforces maker-checker, legal transitions, day-count timers & audit logging."""

    def __init__(
        self,
        *,
        config: CaseWorkflowConfig | None = None,
        audit_log: AuditLog | None = None,
    ) -> None:
        self.config = config if config is not None else CaseWorkflowConfig()
        self.audit = audit_log if audit_log is not None else AuditLog()

    def _record(
        self,
        case: CaseRecord,
        new_status: CaseStatus,
        *,
        now: datetime,
        event_id: str,
        reason_code: str,
        reason_detail: str,
        action: HoldAction = HoldAction.MAINTAIN,
        prev_hold: int | None = None,
        new_hold: int | None = None,
    ) -> None:
        case.status = new_status
        case.history.append((now, new_status, reason_code))
        ph = case.hold_amount_minor if prev_hold is None else prev_hold
        nh = case.hold_amount_minor if new_hold is None else new_hold
        self.audit.append(
            case_id=case.case_id,
            account_id=case.account_id,
            event_id=event_id,
            decided_at=now,
            action=action,
            prev_hold_minor=ph,
            new_hold_minor=nh,
            reason_code=reason_code,
            reason_detail=reason_detail,
            policy_version="workflow-rbi2026-v1",
        )

    def create_case(
        self, *, case_id: str, account_id: str, seed_tx_id: str, maker_id: str, created_at: datetime
    ) -> CaseRecord:
        case = CaseRecord(
            case_id=case_id,
            account_id=account_id,
            seed_tx_id=seed_tx_id,
            maker_id=maker_id,
        )
        self._record(
            case,
            CaseStatus.ALERTED,
            now=created_at,
            event_id=f"CRT-{case_id}",
            reason_code="OBJECTIVE_ALERT",
            reason_detail=f"Case opened by maker={maker_id} for seed={seed_tx_id}",
        )
        return case

    def submit_for_approval(
        self, case: CaseRecord, *, now: datetime, proposed_hold_minor: int, event_id: str
    ) -> None:
        if case.status != CaseStatus.ALERTED:
            raise InvalidTransitionError(f"Cannot submit from {case.status}")
        if proposed_hold_minor <= 0:
            raise InvalidTransitionError("Proposed hold must be > 0 minor units")
        self._record(
            case,
            CaseStatus.PENDING_APPROVAL,
            now=now,
            event_id=event_id,
            reason_code="SUBMITTED_FOR_APPROVAL",
            reason_detail=f"Proposed partial hold={proposed_hold_minor}",
            prev_hold=0,
            new_hold=0,
        )

    def dismiss(self, case: CaseRecord, *, now: datetime, event_id: str, reason: str) -> None:
        if case.status not in (CaseStatus.ALERTED, CaseStatus.PENDING_APPROVAL):
            raise InvalidTransitionError(f"Cannot dismiss from {case.status}")
        self._record(
            case,
            CaseStatus.DISMISSED,
            now=now,
            event_id=event_id,
            reason_code="DISMISSED",
            reason_detail=reason,
        )

    def approve_and_place_hold(
        self,
        case: CaseRecord,
        *,
        approver_id: str,
        approver_role: ApproverRole,
        hold_amount_minor: int,
        now: datetime,
        notice_sent_at: datetime | None = None,
        event_id: str,
    ) -> None:
        """Enforce maker-checker separation and senior-officer approval before hold."""
        if case.status != CaseStatus.PENDING_APPROVAL:
            raise InvalidTransitionError(f"Cannot approve hold from {case.status}")
        if approver_id == case.maker_id:
            raise PermissionError("Maker-checker violation: maker cannot self-approve debit hold")
        if approver_role not in (ApproverRole.SENIOR_OFFICER, ApproverRole.NODAL_OFFICER):
            raise PermissionError(
                f"Insufficient authority {approver_role}; senior/nodal officer required"
            )
        if hold_amount_minor <= 0:
            raise InvalidTransitionError("Hold amount must be > 0")

        notice_ts = notice_sent_at if notice_sent_at is not None else now
        if notice_ts < now:
            raise InvalidTransitionError("notice_sent_at cannot precede hold placement")

        prev = case.hold_amount_minor
        case.approver_id = approver_id
        case.approver_role = approver_role
        case.hold_amount_minor = hold_amount_minor
        case.hold_placed_at = now
        case.notice_sent_at = notice_ts
        case.customer_reply_due_at = notice_ts + timedelta(days=self.config.customer_reply_days)
        case.retain_until = _add_years(now, self.config.retention_years)

        self._record(
            case,
            CaseStatus.ACTIVE_HOLD,
            now=now,
            event_id=event_id,
            reason_code="HOLD_APPROVED_NOTICE_SENT",
            reason_detail=(
                f"Approved by {approver_id} ({approver_role.value}); "
                f"reply_due={case.customer_reply_due_at.isoformat()}"
            ),
            action=HoldAction.INIT_HOLD,
            prev_hold=prev,
            new_hold=hold_amount_minor,
        )

    def record_customer_reply(
        self, case: CaseRecord, *, now: datetime, event_id: str, summary: str
    ) -> None:
        if case.status != CaseStatus.ACTIVE_HOLD:
            raise InvalidTransitionError(f"Cannot accept customer reply from {case.status}")
        assert case.customer_reply_due_at is not None
        if now > case.customer_reply_due_at:
            raise InvalidTransitionError("Customer reply window expired; escalate to LEA instead")
        case.customer_replied_at = now
        case.bank_review_due_at = now + timedelta(days=self.config.bank_review_days)
        self._record(
            case,
            CaseStatus.CUSTOMER_REVIEW,
            now=now,
            event_id=event_id,
            reason_code="CUSTOMER_REPLY_RECEIVED",
            reason_detail=f"{summary}; review_due={case.bank_review_due_at.isoformat()}",
        )

    def complete_bank_review(
        self,
        case: CaseRecord,
        *,
        satisfied: bool,
        now: datetime,
        event_id: str,
        note: str,
    ) -> None:
        if case.status != CaseStatus.CUSTOMER_REVIEW:
            raise InvalidTransitionError(f"Cannot complete bank review from {case.status}")
        if satisfied:
            prev = case.hold_amount_minor
            case.hold_amount_minor = 0
            case.released_at = now
            self._record(
                case,
                CaseStatus.RELEASED,
                now=now,
                event_id=event_id,
                reason_code="BANK_REVIEW_SATISFIED",
                reason_detail=note,
                action=HoldAction.RELEASE,
                prev_hold=prev,
                new_hold=0,
            )
        else:
            self._escalate_to_lea(case, now=now, event_id=event_id, reason_detail=note)

    def _escalate_to_lea(
        self, case: CaseRecord, *, now: datetime, event_id: str, reason_detail: str
    ) -> None:
        case.lea_escalated_at = now
        anchor = (
            case.hold_placed_at
            if (self.config.lea_timer_anchor == "hold_date" and case.hold_placed_at is not None)
            else now
        )
        # No statutory directive within 30 calendar days => eligible for lift on day 31.
        case.lea_expiry_due_at = anchor + timedelta(days=self.config.lea_wait_days)
        self._record(
            case,
            CaseStatus.ESCALATED_LEA,
            now=now,
            event_id=event_id,
            reason_code="ESCALATED_TO_LEA",
            reason_detail=(
                f"{reason_detail}; anchor={self.config.lea_timer_anchor}; "
                f"lea_expiry_due={case.lea_expiry_due_at.isoformat()}"
            ),
            action=HoldAction.ESCALATE,
        )

    def record_lea_directive(
        self, case: CaseRecord, *, now: datetime, event_id: str, directive_ref: str
    ) -> None:
        if case.status != CaseStatus.ESCALATED_LEA:
            raise InvalidTransitionError(f"Cannot record LEA directive from {case.status}")
        self._record(
            case,
            CaseStatus.LEGAL_FREEZE,
            now=now,
            event_id=event_id,
            reason_code="LEA_STATUTORY_DIRECTIVE",
            reason_detail=f"Directive ref={directive_ref}",
        )

    def complete_edd_release(
        self, case: CaseRecord, *, now: datetime, event_id: str, edd_note: str
    ) -> None:
        if case.status != CaseStatus.AUTO_RELEASE_EDD:
            raise InvalidTransitionError(f"Cannot complete EDD release from {case.status}")
        prev = case.hold_amount_minor
        case.hold_amount_minor = 0
        case.released_at = now
        self._record(
            case,
            CaseStatus.RELEASED,
            now=now,
            event_id=event_id,
            reason_code="AUTO_RELEASE_DAY31_EDD_OK",
            reason_detail=edd_note,
            action=HoldAction.RELEASE,
            prev_hold=prev,
            new_hold=0,
        )

    def close_restored(
        self, case: CaseRecord, *, now: datetime, event_id: str, note: str
    ) -> None:
        if case.status != CaseStatus.LEGAL_FREEZE:
            raise InvalidTransitionError(f"Cannot restore/close from {case.status}")
        prev = case.hold_amount_minor
        case.hold_amount_minor = 0
        case.released_at = now
        self._record(
            case,
            CaseStatus.CLOSED_RESTORED,
            now=now,
            event_id=event_id,
            reason_code="LEGAL_RESOLUTION_CLOSED",
            reason_detail=note,
            action=HoldAction.RELEASE,
            prev_hold=prev,
            new_hold=0,
        )

    def advance_timers(self, case: CaseRecord, *, now: datetime) -> list[CaseStatus]:
        """Fire regulatory deadline transitions strictly when timers expire."""
        fired: list[CaseStatus] = []
        if (
            case.status == CaseStatus.ACTIVE_HOLD
            and case.customer_reply_due_at is not None
            and now > case.customer_reply_due_at
        ):
            self._escalate_to_lea(
                case,
                now=now,
                event_id=f"TMR-7D-{case.case_id}",
                reason_detail="No customer explanation received within 7 calendar days.",
            )
            fired.append(case.status)

        if (
            case.status == CaseStatus.ESCALATED_LEA
            and case.lea_expiry_due_at is not None
            and now > case.lea_expiry_due_at
        ):
            self._record(
                case,
                CaseStatus.AUTO_RELEASE_EDD,
                now=now,
                event_id=f"TMR-30D-{case.case_id}",
                reason_code="LEA_30D_TIMEOUT_DAY31",
                reason_detail="No statutory directive received within 30 calendar days; lift pending EDD.",
            )
            fired.append(case.status)
        return fired

    def open_grievance(
        self, case: CaseRecord, *, ticket_id: str, opened_at: datetime
    ) -> GrievanceTicket:
        ticket = GrievanceTicket(
            ticket_id=ticket_id,
            case_id=case.case_id,
            opened_at=opened_at,
            due_at=opened_at + timedelta(days=self.config.grievance_resolution_days),
        )
        case.grievances.append(ticket)
        return ticket
