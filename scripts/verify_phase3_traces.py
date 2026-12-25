"""Phase 3 trace verification table across all 7 synthetic scenario families."""

from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from holdright.domain import EventType, TransactionEvent  # noqa: E402
from holdright.ingestion import generate_all_scenarios  # noqa: E402
from holdright.replay import EventTimeReplayEngine  # noqa: E402
from holdright.tracing import MultiRuleTracer  # noqa: E402


def main() -> None:
    print("=== PHASE 3 MULTI-RULE TRACING ACROSS ALL 7 SCENARIOS (lag=30m) ===")
    for case in generate_all_scenarios(complaint_lag=timedelta(minutes=30), seed=42):
        tracer = MultiRuleTracer(case.case_id, accounts=case.accounts)
        engine = EventTimeReplayEngine(case.events)
        last_ts = None
        for ev, _ in engine.stream():
            last_ts = ev.visible_time
            if isinstance(ev.payload, TransactionEvent):
                tracer.observe_transaction(ev.payload)
            elif ev.event_type == EventType.COMPLAINT_REPORTED:
                tracer.activate_case(case.seed_tx_id)
        assert last_ts is not None
        reps = tracer.conservation_reports()
        assert all(r.is_exact for r in reps.values())
        print(f"\n[{case.family}] seed=INR {case.seed_amount_minor / 100:,.2f} (exact=ALL)")
        for s in tracer.snapshot_all_touched(event_id="END", as_of_time=last_ts):
            tag = " [OFFRAMP]" if s.is_offramp else ""
            print(
                f"  {s.account_id:10s}{tag:10s} bal={s.balance_minor / 100:10,.2f} | "
                f"FIFO={s.fifo_minor / 100:9,.2f} PROP={s.prop_minor / 100:9,.2f} "
                f"LIFO={s.lifo_minor / 100:9,.2f} | floor={s.floor_minor / 100:9,.2f} "
                f"band={s.band_minor / 100:9,.2f}"
            )


if __name__ == "__main__":
    main()
