"""Phase 4 benchmark runner: HoldRight vs 5 baselines, lag sweep & ablations."""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from holdright.eval import evaluate_workload, generate_mixed_workload, simulate_case  # noqa: E402
from holdright.ingestion import SCENARIO_FAMILIES, generate_scenario  # noqa: E402
from holdright.policy import (  # noqa: E402
    BaselineStaticPolicy,
    HoldRightPolicy,
    OracleHindsightPolicy,
)

REPORT_PATH = ROOT / "reports" / "phase4_policy_benchmark.json"


def _policies():
    return [
        BaselineStaticPolicy("full_freeze"),
        BaselineStaticPolicy("onetime_fifo"),
        BaselineStaticPolicy("onetime_prop"),
        BaselineStaticPolicy("onetime_ceiling"),
        HoldRightPolicy(policy_name="holdright_start_low", alpha_init=0.0),
        HoldRightPolicy(policy_name="holdright_cost_init", alpha_init=None),
        OracleHindsightPolicy(),
    ]


def main() -> None:
    print("=== 1. MIXED 42-CASE WORKLOAD (lag=30m, WITH merchant reply) ===")
    cases_30m = generate_mixed_workload(
        complaint_lag=timedelta(minutes=30), n_seeds=6, include_customer_reply=True
    )
    mixed_with_reply = {}
    for pol in _policies():
        agg, _ = evaluate_workload(cases_30m, pol, daily_capacity=15)
        mixed_with_reply[pol.policy_name] = asdict(agg)
        print(
            f"  {agg.policy_name:22s} | int={agg.weighted_intercept_pct:5.2f}% | "
            f"inn_days={agg.total_innocent_inr_days:12,.1f} | wrong={agg.total_wrong_hold_accounts:2d} | "
            f"resizes={agg.total_hold_changes:3d} | esc={agg.total_escalations:3d} | "
            f"exp={agg.queue_expiry_rate * 100:5.1f}%"
        )

    print("\n=== 2. NO-REPLY ABLATION (lag=30m, NO early customer clearance) ===")
    cases_no_reply = generate_mixed_workload(
        complaint_lag=timedelta(minutes=30), n_seeds=6, include_customer_reply=False
    )
    mixed_no_reply = {}
    for pol in _policies():
        agg, _ = evaluate_workload(cases_no_reply, pol, daily_capacity=15)
        mixed_no_reply[pol.policy_name] = asdict(agg)
        print(
            f"  {agg.policy_name:22s} | int={agg.weighted_intercept_pct:5.2f}% | "
            f"inn_days={agg.total_innocent_inr_days:12,.1f} | wrong={agg.total_wrong_hold_accounts:2d}"
        )

    print("\n=== 3. COMPLAINT-LAG SWEEP (1m, 5m, 30m, 2h, 24h) ===")
    lag_sweep = {}
    for mins in (1, 5, 30, 120, 1440):
        wl = generate_mixed_workload(
            complaint_lag=timedelta(minutes=mins), n_seeds=6, include_customer_reply=True
        )
        row = {}
        for pol in [
            BaselineStaticPolicy("full_freeze"),
            BaselineStaticPolicy("onetime_prop"),
            BaselineStaticPolicy("onetime_ceiling"),
            HoldRightPolicy(policy_name="holdright_start_low", alpha_init=0.0),
            HoldRightPolicy(policy_name="holdright_cost_init", alpha_init=None),
        ]:
            agg, _ = evaluate_workload(wl, pol, daily_capacity=15)
            row[pol.policy_name] = {
                "weighted_intercept_pct": round(agg.weighted_intercept_pct, 2),
                "total_innocent_inr_days": round(agg.total_innocent_inr_days, 1),
            }
        lag_sweep[f"{mins}m"] = row
        print(f"  lag={mins:4d}m | " + " | ".join(
            f"{k}={v['weighted_intercept_pct']:.1f}% ({v['total_innocent_inr_days']:,.0f}d)"
            for k, v in row.items()
        ))

    print("\n=== 4. PER-SCENARIO BREAKDOWN (lag=30m, 1 seed each) ===")
    per_scenario = {}
    for fam in SCENARIO_FAMILIES:
        c = generate_scenario(
            fam,
            complaint_lag=timedelta(minutes=30),
            seed=42,
            include_customer_reply=(fam == "innocent_merchant"),
        )
        per_scenario[fam] = {}
        for pol in _policies():
            res = simulate_case(c, pol)
            per_scenario[fam][pol.policy_name] = {
                "intercept_pct": round(res.intercept_pct, 2),
                "innocent_inr_days": round(res.innocent_inr_days, 1),
                "wrong_holds": res.wrong_hold_accounts,
            }
        print(
            f"  {fam:24s} | "
            + " | ".join(
                f"{k}={v['intercept_pct']:.0f}%"
                for k, v in per_scenario[fam].items()
                if k in ("full_freeze", "onetime_prop", "onetime_ceiling", "holdright_start_low", "holdright_cost_init")
            )
        )

    out = {
        "note": "Synthetic HoldRight scenarios (NOT real Indian UPI). Shadow GT uses proportional mixing.",
        "mixed_42_with_reply": mixed_with_reply,
        "mixed_42_no_reply_ablation": mixed_no_reply,
        "lag_sweep": lag_sweep,
        "per_scenario_lag30m": per_scenario,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"\nSaved {REPORT_PATH}")


if __name__ == "__main__":
    main()
