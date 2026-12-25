"""Phase 7: One-shot sealed test evaluation (Sep 9-10) + no_day_of_week sensitivity check.

Evaluates the FROZEN Phase 2 models strictly once on the previously untouched
2022-09-09..2022-09-10 window (845,157 non-self-loop rows). Zero test tuning.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from holdright.features import ALL_FEATURES  # noqa: E402
from holdright.scoring import (  # noqa: E402
    LightGBMScorer,
    compute_metrics,
    score_rules_v1_matrix,
)

SHARD_DIR = ROOT / "data" / "processed" / "hi_small_causal_shards"
MODEL_BUNDLE = ROOT / "models" / "phase2" / "scorers_phase2.joblib"
OUT_PATH = ROOT / "reports" / "phase7_final_test_metrics.json"


def _load(days: list[str]) -> tuple[np.ndarray, np.ndarray]:
    return (
        np.vstack([np.load(SHARD_DIR / f"X_{d}.npy") for d in days]),
        np.concatenate([np.load(SHARD_DIR / f"y_{d}.npy") for d in days]),
    )


def main() -> None:
    bundle = joblib.load(MODEL_BUNDLE)
    X_test, y_test = _load(["2022-09-09", "2022-09-10"])
    print(f"Sealed test (Sep 9-10): rows={len(y_test):,}, pos={int(y_test.sum()):,} ({100*y_test.mean():.4f}%)")

    sealed_metrics = {
        "rules_v1": compute_metrics(y_test, score_rules_v1_matrix(X_test)[0]),
        "logreg_tabular": compute_metrics(y_test, bundle["lr_tab"].predict_proba(X_test)),
        "logreg_tabular_plus_graph": compute_metrics(y_test, bundle["lr_all"].predict_proba(X_test)),
        "lightgbm_tabular": compute_metrics(y_test, bundle["lgb_tab"].predict_proba(X_test)),
        "lightgbm_tabular_plus_graph": compute_metrics(y_test, bundle["lgb_all"].predict_proba(X_test)),
    }

    print("\n=== SEALED TEST RESULTS (ONE-SHOT, 2022-09-09..10) ===")
    print(f"{'MODEL':28s} | {'PR-AUC':>7s} | {'ROC-AUC':>7s} | {'BRIER':>8s} | {'ECE':>7s} | {'R@0.5%':>7s} | {'P@0.5%':>7s}")
    for name, m in sealed_metrics.items():
        cap = m["at_review_capacity"]["0.50%"]
        print(
            f"{name:28s} | {m['pr_auc']:7.4f} | {m['roc_auc']:7.4f} | "
            f"{m['brier_score']:8.5f} | {m['ece_10bin']:7.5f} | "
            f"{cap['recall_at_k']:7.4f} | {cap['precision_at_k']:7.4f}"
        )

    # Sensitivity ablation flagged in docs/06_ml_model_card.md: drop `day_of_week`.
    print("\nRunning sensitivity check: LightGBM full WITHOUT day_of_week...")
    X_train, y_train = _load([f"2022-09-{d:02d}" for d in range(1, 7)])
    X_cal, y_cal = _load(["2022-09-07"])
    X_val, y_val = _load(["2022-09-08"])
    dow_idx = ALL_FEATURES.index("day_of_week")
    no_dow_idx = [i for i in range(len(ALL_FEATURES)) if i != dow_idx]

    lgb_no_dow = (
        LightGBMScorer(feature_indices=no_dow_idx)
        .fit(X_train, y_train, X_early_stop=X_cal, y_early_stop=y_cal)
        .calibrate(X_cal, y_cal)
    )
    no_dow_val = compute_metrics(y_val, lgb_no_dow.predict_proba(X_val))
    no_dow_test = compute_metrics(y_test, lgb_no_dow.predict_proba(X_test))

    print(
        f"  no_day_of_week | val_PR={no_dow_val['pr_auc']:.4f} val_ROC={no_dow_val['roc_auc']:.4f} "
        f"| test_PR={no_dow_test['pr_auc']:.4f} test_ROC={no_dow_test['roc_auc']:.4f} "
        f"best_iter={lgb_no_dow.model.best_iteration_}"
    )

    out = {
        "note": "One-shot evaluation of frozen Phase 2 models on untouched Sep 9-10 sealed test set.",
        "sealed_test_metrics": sealed_metrics,
        "sensitivity_no_day_of_week": {
            "val_eval_2022_09_08": no_dow_val,
            "sealed_test_2022_09_09_10": no_dow_test,
            "best_iteration": int(lgb_no_dow.model.best_iteration_),
        },
    }
    OUT_PATH.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"\nSaved {OUT_PATH}")


if __name__ == "__main__":
    main()
