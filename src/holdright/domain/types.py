"""Core immutable domain models and exact minor-unit money utilities."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN
from enum import Enum
from typing import Any


CURRENCY_DECIMALS: dict[str, int] = {
    "INR": 2,
    "Rupee": 2,
    "USD": 2,
    "US Dollar": 2,
    "EUR": 2,
    "Euro": 2,
    "GBP": 2,
    "UK Pound": 2,
    "CNY": 2,
    "Yuan": 2,
    "CAD": 2,
    "Canadian Dollar": 2,
    "AUD": 2,
    "Australian Dollar": 2,
    "MXN": 2,
    "Mexican Peso": 2,
    "CHF": 2,
    "Swiss Franc": 2,
    "BRL": 2,
    "Brazil Real": 2,
    "RUB": 2,
    "Ruble": 2,
    "SAR": 2,
    "Saudi Riyal": 2,
    "ILS": 2,
    "Shekel": 2,
    "JPY": 0,
    "Yen": 0,
    "BTC": 8,
    "Bitcoin": 8,
    "SYNTH": 2,
}


def currency_scale(currency: str) -> int:
    """Return integer decimal places for exact minor-unit representation."""
    if currency not in CURRENCY_DECIMALS:
        raise ValueError(f"Unsupported currency precision for {currency!r}")
    return CURRENCY_DECIMALS[currency]


def to_minor_units(amount: str | int | Decimal, currency: str = "INR") -> int:
    """Convert an amount to exact integer minor units (e.g., paise / cents / satoshis).

    Rejects floats implicitly by not accepting float in the signature contract
    (runtime guard included) to prevent binary floating-point ledger drift.
    """
    if isinstance(amount, float):
        raise TypeError("Refusing float for money conversion; pass str, int, or Decimal.")
    scale = currency_scale(currency)
    try:
        dec = Decimal(str(amount).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid money amount: {amount!r}") from exc
    if not dec.is_finite():
        raise ValueError(f"Non-finite money amount: {amount!r}")
    if dec < 0:
        raise ValueError(f"Negative money amount not allowed: {amount!r}")
    quantizer = Decimal(10) ** (-scale)
    scaled = dec.quantize(quantizer, rounding=ROUND_HALF_EVEN) * (10**scale)
    return int(scaled)


def from_minor_units(minor: int, currency: str = "INR") -> Decimal:
    """Convert integer minor units back to a quantized Decimal."""
    scale = currency_scale(currency)
    return (Decimal(minor) / (Decimal(10) ** scale)).quantize(Decimal(10) ** (-scale))


class DatasetSource(str, Enum):
    IBM_AML_HI_SMALL = "ibm_aml_hi_small"
    IBM_AMLSIM_20K = "ibm_amlsim_20k"
    HOLDRIGHT_SCENARIO = "holdright_scenario"


class AccountArchetype(str, Enum):
    UNKNOWN = "unknown"
    VICTIM = "victim"
    MULE = "mule"
    COLLECTOR = "collector"
    MERCHANT = "merchant"
    SALARY = "salary"
    OFFRAMP_OPAQUE = "offramp_opaque"
    CORP = "corp"


class EventType(str, Enum):
    TRANSACTION = "transaction"
    COMPLAINT_REPORTED = "complaint_reported"
    CUSTOMER_EXPLANATION = "customer_explanation"
    BANK_REVIEW_DECISION = "bank_review_decision"
    LEA_DIRECTIVE = "lea_directive"
    TIMER_EXPIRED = "timer_expired"


@dataclass(frozen=True, slots=True)
class Account:
    """Pseudonymous account record (no PII)."""

    account_id: str
    bank_id: str
    currency: str = "INR"
    initial_balance_minor: int = 0
    archetype: AccountArchetype = AccountArchetype.UNKNOWN
    created_at: datetime | None = None
    source: DatasetSource = DatasetSource.HOLDRIGHT_SCENARIO

    def __post_init__(self) -> None:
        if self.initial_balance_minor < 0:
            raise ValueError("initial_balance_minor must be >= 0")


@dataclass(frozen=True, slots=True)
class TransactionEvent:
    """Replay-visible financial transfer.

    Intentionally excludes any ground-truth fraud/laundering label so downstream
    tracing, feature extraction, and hold policies cannot leak target labels.
    """

    tx_id: str
    event_time: datetime
    visible_time: datetime
    from_account_id: str
    to_account_id: str
    amount_paid_minor: int
    payment_currency: str
    amount_received_minor: int
    receiving_currency: str
    channel: str
    source: DatasetSource
    is_self_loop: bool = False
    is_fx_mismatch: bool = False
    case_hint: str | None = None

    def __post_init__(self) -> None:
        if self.visible_time < self.event_time:
            raise ValueError("visible_time cannot precede event_time")
        if self.amount_paid_minor < 0 or self.amount_received_minor < 0:
            raise ValueError("transaction amounts must be >= 0")


@dataclass(frozen=True, slots=True)
class EvidenceEvent:
    """Non-transaction causal event (complaint, customer reply, review, LEA, timer)."""

    event_id: str
    event_type: EventType
    event_time: datetime
    visible_time: datetime
    case_id: str
    account_id: str | None = None
    seed_tx_id: str | None = None
    amount_minor: int = 0
    payload: tuple[tuple[str, Any], ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if self.event_type == EventType.TRANSACTION:
            raise ValueError("Use TransactionEvent for transaction events")
        if self.visible_time < self.event_time:
            raise ValueError("visible_time cannot precede event_time")


@dataclass(frozen=True, slots=True)
class LabelRecord:
    """Ground-truth label kept strictly separate from the replay stream."""

    entity_id: str  # tx_id or account_id
    is_illicit: bool
    label_kind: str  # "tx_laundering", "account_fraud", "scenario_tainted"
    pattern_tag: str = ""
    tainted_amount_minor: int | None = None
    source: DatasetSource = DatasetSource.HOLDRIGHT_SCENARIO


@dataclass(frozen=True, slots=True)
class ReplayEvent:
    """Unified, deterministically sortable envelope emitted by ReplayEngine."""

    visible_time: datetime
    sort_priority: int
    event_id: str
    event_type: EventType
    payload: TransactionEvent | EvidenceEvent

    def sort_key(self) -> tuple[datetime, int, str]:
        return (self.visible_time, self.sort_priority, self.event_id)

    @classmethod
    def from_transaction(cls, tx: TransactionEvent) -> ReplayEvent:
        return cls(
            visible_time=tx.visible_time,
            sort_priority=0,
            event_id=tx.tx_id,
            event_type=EventType.TRANSACTION,
            payload=tx,
        )

    @classmethod
    def from_evidence(cls, ev: EvidenceEvent) -> ReplayEvent:
        # Process evidence arriving at the exact same timestamp after settlements.
        return cls(
            visible_time=ev.visible_time,
            sort_priority=1,
            event_id=ev.event_id,
            event_type=ev.event_type,
            payload=ev,
        )


@dataclass(slots=True)
class ValidationReport:
    """Data-quality summary emitted by every ingestion adapter."""

    source: DatasetSource
    rows_read: int = 0
    rows_kept: int = 0
    rows_skipped: int = 0
    out_of_order_count: int = 0
    self_loop_count: int = 0
    fx_mismatch_count: int = 0
    illicit_label_count: int = 0
    currency_counts: dict[str, int] = field(default_factory=dict)
    format_counts: dict[str, int] = field(default_factory=dict)
    min_time: datetime | None = None
    max_time: datetime | None = None
