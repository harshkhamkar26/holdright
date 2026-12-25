"""Reproducible Phase 1 profiling script for real local datasets and scenarios."""

from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from holdright.ingestion import (  # noqa: E402
    generate_all_scenarios,
    load_ibm_aml_hi_small,
    load_ibm_amlsim_sample,
)
from holdright.replay import EventTimeReplayEngine  # noqa: E402


def main() -> None:
    print("=== 1. HoldRight Synthetic Scam & 2027-28 Scenarios ===")
    for case in generate_all_scenarios(complaint_lag=timedelta(minutes=30), seed=42):
        engine = EventTimeReplayEngine(case.events)
        st = engine.stats
        print(
            f"  {case.family:24s} events={st.total_emitted_events:2d} "
            f"seed_inr={case.seed_amount_minor / 100:10.2f} "
            f"span={(st.end_time - st.start_time) if st.start_time and st.end_time else '0'}"
        )

    amlsim_path = Path("data/raw/ibm_amlsim_sample/20K_cycle200.tgz")
    if amlsim_path.exists():
        print("\n=== 2. IBM AMLSim Sample (20K_cycle200, Apache-2.0) ===")
        sim = load_ibm_amlsim_sample(amlsim_path)
        print(
            f"  nodes={len(sim.accounts or {})} fraud_nodes={sim.report.illicit_label_count} "
            f"tx={sim.report.rows_kept} self_loops={sim.report.self_loop_count} "
            f"out_of_order={sim.report.out_of_order_count}"
        )

    hi_small_path = Path("data/raw/ibm_aml_hi_small/HI-Small_Trans.csv.zip")
    if hi_small_path.exists():
        print("\n=== 3. IBM AML HI-Small FULL Scan (CDLA-Sharing-1.0) ===")
        # Stream only counts without keeping 5M TransactionEvent objects in RAM for profiling.
        import csv
        import io
        import zipfile
        from datetime import datetime, timezone

        rows = 0
        laund = 0
        self_loops = 0
        fx = 0
        out_of_order = 0
        prev_ts = None
        min_ts = None
        max_ts = None
        currencies: dict[str, int] = {}
        with zipfile.ZipFile(hi_small_path) as zf, zf.open("HI-Small_Trans.csv") as raw:
            reader = csv.reader(io.TextIOWrapper(raw, encoding="utf-8", newline=""))
            next(reader)
            for row in reader:
                rows += 1
                ts = datetime.strptime(row[0].strip(), "%Y/%m/%d %H:%M").replace(
                    tzinfo=timezone.utc
                )
                if prev_ts is not None and ts < prev_ts:
                    out_of_order += 1
                prev_ts = ts
                if min_ts is None or ts < min_ts:
                    min_ts = ts
                if max_ts is None or ts > max_ts:
                    max_ts = ts
                if row[10].strip() == "1":
                    laund += 1
                if row[1] == row[3] and row[2] == row[4]:
                    self_loops += 1
                if row[6] != row[8]:
                    fx += 1
                c = row[8].strip()
                currencies[c] = currencies.get(c, 0) + 1
        print(
            f"  rows={rows:,} laundering={laund:,} ({100 * laund / rows:.4f}%) "
            f"self_loops={self_loops:,} ({100 * self_loops / rows:.2f}%) "
            f"fx_mismatch={fx:,} ({100 * fx / rows:.2f}%) "
            f"out_of_order={out_of_order:,}"
        )
        print(f"  time_range={min_ts.isoformat()} -> {max_ts.isoformat()}")
        top_cur = sorted(currencies.items(), key=lambda kv: -kv[1])[:6]
        print(f"  top_currencies={top_cur}")


if __name__ == "__main__":
    main()
