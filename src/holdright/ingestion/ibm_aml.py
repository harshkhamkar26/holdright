"""Adapter for IBM Transactions for Anti-Money Laundering (HI-Small, CDLA-Sharing-1.0).

Handles all real-data schema quirks verified in data/README.md:
1. Duplicate header column name `Account` (positional mapping: col 2 = from, col 4 = to).
2. Unsorted rows (`EventTimeReplayEngine` sorts stably by visible_time).
3. Account IDs scoped with bank ID (`bank_id:account_number`) to prevent collisions.
4. Currency-aware exact integer minor units (e.g., JPY=0, fiat=2, BTC=8).
5. Explicit flagging of self-loops (`Reinvestment`) and FX mismatches.
6. Strict separation of ground-truth `Is Laundering` labels from `TransactionEvent`.
"""

from __future__ import annotations

import csv
import io
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from holdright.domain import (
    Account,
    DatasetSource,
    LabelRecord,
    TransactionEvent,
    ValidationReport,
    to_minor_units,
)


EXPECTED_HEADER = [
    "Timestamp",
    "From Bank",
    "Account",
    "To Bank",
    "Account",
    "Amount Received",
    "Receiving Currency",
    "Amount Paid",
    "Payment Currency",
    "Payment Format",
    "Is Laundering",
]


@dataclass(slots=True)
class LoadedDataset:
    transactions: list[TransactionEvent]
    labels: list[LabelRecord]
    report: ValidationReport
    accounts: dict[str, Account] | None = None


def _parse_ibm_timestamp(raw: str) -> datetime:
    # IBM HI-Small format: "2022/09/01 00:20" (minute resolution, treated as UTC)
    return datetime.strptime(raw.strip(), "%Y/%m/%d %H:%M").replace(tzinfo=timezone.utc)


def load_ibm_aml_hi_small(
    path: Path,
    *,
    max_rows: int | None = None,
    currency_filter: str | None = None,
    exclude_self_loops: bool = False,
    exclude_fx_mismatch: bool = False,
) -> LoadedDataset:
    """Load HI-Small transactions from either `.csv.zip` or plain `.csv`.

    Ground-truth `Is Laundering` tags are placed into `LoadedDataset.labels`
    and never attached to `TransactionEvent`.
    """
    transactions: list[TransactionEvent] = []
    labels: list[LabelRecord] = []
    report = ValidationReport(source=DatasetSource.IBM_AML_HI_SMALL)

    prev_ts: datetime | None = None

    def _consume_reader(reader: csv.reader) -> None:
        nonlocal prev_ts
        header = next(reader)
        if header != EXPECTED_HEADER:
            raise ValueError(f"Unexpected HI-Small header: {header!r}")

        for row_idx, row in enumerate(reader):
            if max_rows is not None and report.rows_read >= max_rows:
                break
            report.rows_read += 1

            ts = _parse_ibm_timestamp(row[0])
            if prev_ts is not None and ts < prev_ts:
                report.out_of_order_count += 1
            prev_ts = ts

            if report.min_time is None or ts < report.min_time:
                report.min_time = ts
            if report.max_time is None or ts > report.max_time:
                report.max_time = ts

            from_acct = f"{row[1].strip()}:{row[2].strip()}"
            to_acct = f"{row[3].strip()}:{row[4].strip()}"
            recv_cur = row[6].strip()
            pay_cur = row[8].strip()
            pay_fmt = row[9].strip()
            is_laund = row[10].strip() == "1"

            is_self = from_acct == to_acct
            is_fx = recv_cur != pay_cur

            report.currency_counts[pay_cur] = report.currency_counts.get(pay_cur, 0) + 1
            report.format_counts[pay_fmt] = report.format_counts.get(pay_fmt, 0) + 1
            if is_self:
                report.self_loop_count += 1
            if is_fx:
                report.fx_mismatch_count += 1
            if is_laund:
                report.illicit_label_count += 1

            if currency_filter is not None and (
                pay_cur != currency_filter or recv_cur != currency_filter
            ):
                report.rows_skipped += 1
                continue
            if exclude_self_loops and is_self:
                report.rows_skipped += 1
                continue
            if exclude_fx_mismatch and is_fx:
                report.rows_skipped += 1
                continue

            tx_id = f"IBM-{row_idx:07d}"
            amt_recv_minor = to_minor_units(row[5], recv_cur)
            amt_paid_minor = to_minor_units(row[7], pay_cur)

            tx = TransactionEvent(
                tx_id=tx_id,
                event_time=ts,
                visible_time=ts,
                from_account_id=from_acct,
                to_account_id=to_acct,
                amount_paid_minor=amt_paid_minor,
                payment_currency=pay_cur,
                amount_received_minor=amt_recv_minor,
                receiving_currency=recv_cur,
                channel=pay_fmt,
                source=DatasetSource.IBM_AML_HI_SMALL,
                is_self_loop=is_self,
                is_fx_mismatch=is_fx,
            )
            transactions.append(tx)
            labels.append(
                LabelRecord(
                    entity_id=tx_id,
                    is_illicit=is_laund,
                    label_kind="tx_laundering",
                    source=DatasetSource.IBM_AML_HI_SMALL,
                )
            )
            report.rows_kept += 1

    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as zf:
            csv_names = [n for n in zf.namelist() if n.endswith(".csv")]
            if not csv_names:
                raise FileNotFoundError(f"No CSV file found inside {path}")
            with zf.open(csv_names[0]) as raw_f:
                reader = csv.reader(io.TextIOWrapper(raw_f, encoding="utf-8", newline=""))
                _consume_reader(reader)
    else:
        with path.open("r", encoding="utf-8", newline="") as f:
            _consume_reader(csv.reader(f))

    return LoadedDataset(transactions=transactions, labels=labels, report=report)


def load_ibm_aml_accounts(path: Path, *, max_rows: int | None = None) -> dict[str, Account]:
    """Load HI-Small_accounts.csv keyed by `bank_id:account_number`."""
    accounts: dict[str, Account] = {}
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader):
            if max_rows is not None and idx >= max_rows:
                break
            bank_id = row["Bank ID"].strip()
            acct_num = row["Account Number"].strip()
            acct_id = f"{bank_id}:{acct_num}"
            accounts[acct_id] = Account(
                account_id=acct_id,
                bank_id=bank_id,
                currency="USD",
                source=DatasetSource.IBM_AML_HI_SMALL,
            )
    return accounts
