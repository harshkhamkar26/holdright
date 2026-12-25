"""Adapter for IBM AMLSim official sample fixture (`20K_cycle200.tgz`, Apache-2.0)."""

from __future__ import annotations

import csv
import io
import tarfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from holdright.domain import (
    Account,
    DatasetSource,
    LabelRecord,
    TransactionEvent,
    ValidationReport,
    to_minor_units,
)

from .ibm_aml import LoadedDataset

DEFAULT_EPOCH = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)


def load_ibm_amlsim_sample(
    tgz_path: Path,
    *,
    epoch: datetime = DEFAULT_EPOCH,
    step_duration: timedelta = timedelta(hours=1),
    currency: str = "SYNTH",
    max_rows: int | None = None,
) -> LoadedDataset:
    """Stream nodes and transactions directly from `20K_cycle200.tgz`."""
    accounts: dict[str, Account] = {}
    labels: list[LabelRecord] = []
    transactions: list[TransactionEvent] = []
    report = ValidationReport(source=DatasetSource.IBM_AMLSIM_20K)

    with tarfile.open(tgz_path, "r:gz") as tf:
        nodes_member = next(m for m in tf.getmembers() if m.name.endswith("nodes.csv"))
        tx_member = next(m for m in tf.getmembers() if m.name.endswith("transactions.csv"))

        nodes_f = tf.extractfile(nodes_member)
        assert nodes_f is not None
        for row in csv.DictReader(io.TextIOWrapper(nodes_f, encoding="utf-8", newline="")):
            acct_id = f"SIM-{row['nodeid'].strip()}"
            init_bal = to_minor_units(row["init_balance"], currency)
            is_fraud = row["isFraud"].strip() == "1"
            accounts[acct_id] = Account(
                account_id=acct_id,
                bank_id="SIMBANK",
                currency=currency,
                initial_balance_minor=init_bal,
                source=DatasetSource.IBM_AMLSIM_20K,
            )
            labels.append(
                LabelRecord(
                    entity_id=acct_id,
                    is_illicit=is_fraud,
                    label_kind="account_fraud",
                    pattern_tag="cycle200" if is_fraud else "",
                    source=DatasetSource.IBM_AMLSIM_20K,
                )
            )

        tx_f = tf.extractfile(tx_member)
        assert tx_f is not None
        prev_ts: datetime | None = None
        for row_idx, row in enumerate(
            csv.DictReader(io.TextIOWrapper(tx_f, encoding="utf-8", newline=""))
        ):
            if max_rows is not None and report.rows_read >= max_rows:
                break
            report.rows_read += 1

            step = int(row["time"])
            ts = epoch + step * step_duration
            if prev_ts is not None and ts < prev_ts:
                report.out_of_order_count += 1
            prev_ts = ts

            if report.min_time is None or ts < report.min_time:
                report.min_time = ts
            if report.max_time is None or ts > report.max_time:
                report.max_time = ts

            src = f"SIM-{row['sourceNodeId'].strip()}"
            dst = f"SIM-{row['targetNodeId'].strip()}"
            amt_minor = to_minor_units(row["value"], currency)
            is_self = src == dst
            if is_self:
                report.self_loop_count += 1

            tx_id = f"SIMTX-{row_idx:06d}"
            transactions.append(
                TransactionEvent(
                    tx_id=tx_id,
                    event_time=ts,
                    visible_time=ts,
                    from_account_id=src,
                    to_account_id=dst,
                    amount_paid_minor=amt_minor,
                    payment_currency=currency,
                    amount_received_minor=amt_minor,
                    receiving_currency=currency,
                    channel="SIM_TRANSFER",
                    source=DatasetSource.IBM_AMLSIM_20K,
                    is_self_loop=is_self,
                )
            )
            report.currency_counts[currency] = report.currency_counts.get(currency, 0) + 1
            report.format_counts["SIM_TRANSFER"] = report.format_counts.get("SIM_TRANSFER", 0) + 1
            report.rows_kept += 1

    report.illicit_label_count = sum(1 for lbl in labels if lbl.is_illicit)
    return LoadedDataset(
        transactions=transactions,
        labels=labels,
        report=report,
        accounts=accounts,
    )
