"""Integration tests for IBM AML HI-Small and AMLSim sample adapters."""

from __future__ import annotations

from pathlib import Path

import pytest

from holdright.domain import EventType, ReplayEvent
from holdright.ingestion import load_ibm_aml_accounts, load_ibm_aml_hi_small, load_ibm_amlsim_sample
from holdright.replay import EventTimeReplayEngine

HI_SMALL_ZIP = Path("data/raw/ibm_aml_hi_small/HI-Small_Trans.csv.zip")
HI_SMALL_ACCOUNTS = Path("data/raw/ibm_aml_hi_small/HI-Small_accounts.csv")
AMLSIM_TGZ = Path("data/raw/ibm_amlsim_sample/20K_cycle200.tgz")


@pytest.mark.rawdata
@pytest.mark.skipif(not HI_SMALL_ZIP.exists(), reason="IBM HI-Small zip not present locally")
def test_ibm_hi_small_loader_handles_real_quirks() -> None:
    ds = load_ibm_aml_hi_small(HI_SMALL_ZIP, max_rows=5000)
    assert ds.report.rows_read == 5000
    assert ds.report.rows_kept == 5000
    assert ds.report.out_of_order_count > 0
    assert ds.report.self_loop_count > 0
    assert len(ds.labels) == len(ds.transactions)

    # Confirm duplicate Account columns parsed distinctly with bank_id scoping.
    sample = ds.transactions[0]
    assert ":" in sample.from_account_id and ":" in sample.to_account_id
    assert not hasattr(sample, "is_laundering")

    # Confirm replay engine produces strictly non-decreasing visible_time.
    engine = EventTimeReplayEngine([ReplayEvent.from_transaction(t) for t in ds.transactions])
    times = [ev.visible_time for ev, _ in engine.stream()]
    assert times == sorted(times)
    assert engine.stats.reordered_count > 0


@pytest.mark.rawdata
@pytest.mark.skipif(not HI_SMALL_ACCOUNTS.exists(), reason="IBM HI-Small accounts not present")
def test_ibm_hi_small_accounts_loader() -> None:
    accounts = load_ibm_aml_accounts(HI_SMALL_ACCOUNTS, max_rows=500)
    assert len(accounts) == 500
    any_key = next(iter(accounts))
    assert ":" in any_key


@pytest.mark.rawdata
@pytest.mark.skipif(not AMLSIM_TGZ.exists(), reason="IBM AMLSim fixture not present locally")
def test_ibm_amlsim_sample_loader() -> None:
    ds = load_ibm_amlsim_sample(AMLSIM_TGZ, max_rows=2000)
    assert ds.accounts is not None and len(ds.accounts) == 20000
    assert ds.report.rows_kept == 2000
    assert ds.report.illicit_label_count == 945

    engine = EventTimeReplayEngine([ReplayEvent.from_transaction(t) for t in ds.transactions])
    emitted = sum(1 for ev, _ in engine.stream() if ev.event_type == EventType.TRANSACTION)
    assert emitted == 2000
