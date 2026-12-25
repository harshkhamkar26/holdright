"""Unit tests for exact minor-unit conversion and immutable domain models."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from holdright.domain import (
    DatasetSource,
    EventType,
    EvidenceEvent,
    TransactionEvent,
    from_minor_units,
    to_minor_units,
)


def test_to_minor_units_exact_scales() -> None:
    assert to_minor_units("100.25", "INR") == 10025
    assert to_minor_units("50000", "INR") == 5000000
    assert to_minor_units(Decimal("0.01"), "US Dollar") == 1
    assert to_minor_units("1234", "Yen") == 1234
    assert to_minor_units("0.000123", "Bitcoin") == 12300
    assert from_minor_units(10025, "INR") == Decimal("100.25")
    assert from_minor_units(12300, "Bitcoin") == Decimal("0.00012300")


def test_to_minor_units_rejects_float_negative_nan_and_unknown_currency() -> None:
    with pytest.raises(TypeError, match="float"):
        to_minor_units(12.34, "INR")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Negative"):
        to_minor_units("-1.00", "INR")
    with pytest.raises(ValueError, match="Non-finite"):
        to_minor_units("NaN", "INR")
    with pytest.raises(ValueError, match="Unsupported currency"):
        to_minor_units("10.00", "MARS_COIN")


def test_transaction_event_is_frozen_and_has_no_label_field() -> None:
    ts = datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc)
    tx = TransactionEvent(
        tx_id="TX-1",
        event_time=ts,
        visible_time=ts,
        from_account_id="A",
        to_account_id="B",
        amount_paid_minor=1000,
        payment_currency="INR",
        amount_received_minor=1000,
        receiving_currency="INR",
        channel="INSTANT_P2P",
        source=DatasetSource.HOLDRIGHT_SCENARIO,
    )
    assert not hasattr(tx, "is_laundering")
    assert not hasattr(tx, "is_illicit")
    assert not hasattr(tx, "label")
    with pytest.raises(FrozenInstanceError):
        tx.amount_paid_minor = 999  # type: ignore[misc]


def test_visible_time_cannot_precede_event_time() -> None:
    t0 = datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc)
    t_before = datetime(2026, 11, 1, 9, 59, tzinfo=timezone.utc)
    with pytest.raises(ValueError, match="visible_time"):
        EvidenceEvent(
            event_id="E-1",
            event_type=EventType.COMPLAINT_REPORTED,
            event_time=t0,
            visible_time=t_before,
            case_id="C-1",
        )
