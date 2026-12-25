"""Phase 2: Causal feature build, strict temporal split training, calibration & ablation.

Temporal split (active simulation window 2022-09-01..2022-09-10, non-self-loop rows):
- Train:                  2022-09-01 .. 2022-09-06  (6 days)
- Val-Cal (early stop +
  Platt calibration):     2022-09-07                (1 day)
- Val-Eval (selection):   2022-09-08                (1 day)
- Sealed Final Test:      2022-09-09 .. 2022-09-10  (2 days) -- NOT read unless --eval-test

Excluded tail (documented artifact):
- 2022-09-11 .. 2022-09-18 (1,108 rows, 655 positives; background traffic halted on Sep 10).
"""

from __future__ import annotations

import argparse
import csv
import gc
import io
import json
import sys
import time
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from holdright.features import (  # noqa: E402
    ALL_FEATURES,
    CHANNEL_IDS,
    CURRENCY_IDS,
    TABULAR_FEATURES,
    CausalFeatureExtractor,
)
from holdright.scoring import (  # noqa: E402
    LightGBMScorer,
    LogisticScorer,
    compute_metrics,
    score_rules_v1_matrix,
)

RAW_ZIP = ROOT / "data" / "raw" / "ibm_aml_hi_small" / "HI-Small_Trans.csv.zip"
SHARD_DIR = ROOT / "data" / "processed" / "hi_small_causal_shards"
MODEL_DIR = ROOT / "models" / "phase2"
REPORT_PATH = ROOT / "reports" / "phase2_val_metrics.json"

ACTIVE_DAYS = [f"2022/09/{d:02d}" for d in range(1, 11)]
TRAIN_DAYS = [f"2022-09-{d:02d}" for d in range(1, 7)]
VAL_CAL_DAYS = ["2022-09-07"]
VAL_EVAL_DAYS = ["2022-09-08"]
TEST_DAYS = ["2022-09-09", "2022-09-10"]


def build_causal_shards(*, force: bool = False) -> dict[str, dict[str, int]]:
    """Build memory-safe day-by-day strictly causal feature shards."""
    manifest_path = SHARD_DIR / "manifest.json"
    if manifest_path.exists() and not force:
        print(f"Reusing existing causal shards from {SHARD_DIR}")
        return json.loads(manifest_path.read_text(encoding="utf-8"))

    SHARD_DIR.mkdir(parents=True, exist_ok=True)
    tmp_dir = SHARD_DIR / "_tmp_days"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    print("Step 1/2: Partitioning active window (Sep 1-10, non-self-loop) by day...")
    t0 = time.time()
    writers: dict[str, csv.writer] = {}
    handles: dict[str, io.TextIOWrapper] = {}
    for d in ACTIVE_DAYS:
        tag = d.replace("/", "-")
        fh = (tmp_dir / f"{tag}.csv").open("w", encoding="utf-8", newline="")
        handles[d] = fh
        writers[d] = csv.writer(fh)

    excluded_tail = 0
    excluded_self_loop = 0
    kept = 0
    try:
        with zipfile.ZipFile(RAW_ZIP) as zf, zf.open("HI-Small_Trans.csv") as raw:
            reader = csv.reader(io.TextIOWrapper(raw, encoding="utf-8", newline=""))
            next(reader)
            for row_idx, row in enumerate(reader):
                day = row[0][:10]
                if day not in writers:
                    excluded_tail += 1
                    continue
                if row[1] == row[3] and row[2] == row[4]:
                    excluded_self_loop += 1
                    continue
                # Store compact row with original row_id for deterministic tie-breaking.
                writers[day].writerow(
                    [
                        row_idx,
                        row[0],
                        row[1],
                        row[2],
                        row[3],
                        row[4],
                        row[6],
                        row[7],
                        row[8],
                        row[9],
                        row[10],
                    ]
                )
                kept += 1
    finally:
        for fh in handles.values():
            fh.close()

    print(
        f"  Partitioned in {time.time() - t0:.1f}s: kept={kept:,}, "
        f"excluded_self_loop={excluded_self_loop:,}, excluded_tail={excluded_tail:,}"
    )

    print("Step 2/2: Sorting each day and extracting strictly causal online features...")
    extractor = CausalFeatureExtractor(max_degree_track=128, max_edge_memory=1_500_000)
    acct_map: dict[str, int] = {}
    bank_map: dict[str, int] = {}

    def intern(mapping: dict[str, int], key: str) -> int:
        v = mapping.get(key)
        if v is None:
            v = len(mapping)
            mapping[key] = v
        return v

    manifest: dict[str, dict[str, int]] = {}
    ts_cache: dict[str, tuple[int, int, int]] = {}
    n_feat = len(ALL_FEATURES)

    for d in ACTIVE_DAYS:
        tag = d.replace("/", "-")
        day_csv = tmp_dir / f"{tag}.csv"
        t_day = time.time()
        rows: list[tuple[int, int, int, int, int, int, int, int, int, int, float, int, int]] = []
        with day_csv.open("r", encoding="utf-8", newline="") as f:
            for r in csv.reader(f):
                ts_str = r[1]
                cached = ts_cache.get(ts_str)
                if cached is None:
                    dt = datetime.strptime(ts_str, "%Y/%m/%d %H:%M").replace(tzinfo=timezone.utc)
                    cached = (int(dt.timestamp()), dt.hour, dt.weekday())
                    ts_cache[ts_str] = cached
                ep, hr, dow = cached
                orig_idx = int(r[0])
                fb = intern(bank_map, r[2])
                tb = intern(bank_map, r[4])
                sa = intern(acct_map, f"{r[2]}:{r[3]}")
                da = intern(acct_map, f"{r[4]}:{r[5]}")
                is_fx = 1 if r[6] != r[8] else 0
                amt = float(r[7])
                ch = CHANNEL_IDS.get(r[9], len(CHANNEL_IDS))
                cur = CURRENCY_IDS.get(r[8], len(CURRENCY_IDS))
                lbl = 1 if r[10] == "1" else 0
                rows.append((ep, orig_idx, hr, dow, sa, da, 1 if fb != tb else 0, amt, ch, cur, is_fx, lbl))

        rows.sort(key=lambda x: (x[0], x[1]))
        n = len(rows)
        X = np.empty((n, n_feat), dtype=np.float32)
        y = np.empty(n, dtype=np.uint8)
        for i, rec in enumerate(rows):
            ep, _, hr, dow, sa, da, cb, amt, ch, cur, is_fx, lbl = rec
            X[i] = extractor.extract_and_update_raw(
                ts_epoch_sec=ep,
                hour_of_day=hr,
                day_of_week=dow,
                src_idx=sa,
                dst_idx=da,
                is_cross_bank=cb,
                amount_paid_major=amt,
                channel_id=ch,
                currency_id=cur,
                is_fx_mismatch=is_fx,
                is_self_loop=0,
            )
            y[i] = lbl

        np.save(SHARD_DIR / f"X_{tag}.npy", X)
        np.save(SHARD_DIR / f"y_{tag}.npy", y)
        pos = int(np.sum(y))
        manifest[tag] = {"n_rows": n, "n_pos": pos}
        print(f"  {tag}: rows={n:,} pos={pos:,} ({100 * pos / n:.4f}%) in {time.time() - t_day:.1f}s")
        day_csv.unlink()
        del rows, X, y
        gc.collect()

    tmp_dir.rmdir()
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def load_days(days: list[str]) -> tuple[np.ndarray, np.ndarray]:
    xs = [np.load(SHARD_DIR / f"X_{d}.npy") for d in days]
    ys = [np.load(SHARD_DIR / f"y_{d}.npy") for d in days]
    return np.vstack(xs), np.concatenate(ys)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force-shards", action="store_true")
    parser.add_argument("--eval-test", action="store_true", help="Read sealed Sep 9-10 test set")
    args = parser.parse_args()

    manifest = build_causal_shards(force=args.force_shards)

    print("\nLoading temporal splits (Train: Sep 1-6, Val-Cal: Sep 7, Val-Eval: Sep 8)...")
    X_train, y_train = load_days(TRAIN_DAYS)
    X_cal, y_cal = load_days(VAL_CAL_DAYS)
    X_val, y_val = load_days(VAL_EVAL_DAYS)
    print(
        f"  train={len(y_train):,} (pos={int(y_train.sum()):,}) | "
        f"val_cal={len(y_cal):,} (pos={int(y_cal.sum()):,}) | "
        f"val_eval={len(y_val):,} (pos={int(y_val.sum()):,})"
    )

    tab_idx = list(range(len(TABULAR_FEATURES)))
    all_idx = list(range(len(ALL_FEATURES)))

    results: dict[str, dict] = {}
    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    # 1. rules-v1 (zero training)
    print("\n[1/5] Evaluating rules-v1 on val_eval...")
    rules_val, _ = score_rules_v1_matrix(X_val)
    results["rules_v1"] = compute_metrics(y_val, rules_val)

    # 2. Logistic Regression (tabular only)
    print("[2/5] Training LogisticRegression (tabular only)...")
    lr_tab = LogisticScorer(feature_indices=tab_idx).fit(X_train, y_train).calibrate(X_cal, y_cal)
    results["logreg_tabular"] = compute_metrics(y_val, lr_tab.predict_proba(X_val))

    # 3. Logistic Regression (tabular + causal graph)
    print("[3/5] Training LogisticRegression (tabular + causal graph)...")
    lr_all = LogisticScorer(feature_indices=all_idx).fit(X_train, y_train).calibrate(X_cal, y_cal)
    results["logreg_tabular_plus_graph"] = compute_metrics(y_val, lr_all.predict_proba(X_val))

    # 4. LightGBM (tabular only)
    print("[4/5] Training LightGBM (tabular only)...")
    lgb_tab = (
        LightGBMScorer(feature_indices=tab_idx)
        .fit(X_train, y_train, X_early_stop=X_cal, y_early_stop=y_cal)
        .calibrate(X_cal, y_cal)
    )
    results["lightgbm_tabular"] = compute_metrics(y_val, lgb_tab.predict_proba(X_val))

    # 5. LightGBM (tabular + causal graph)
    print("[5/5] Training LightGBM (tabular + causal graph)...")
    lgb_all = (
        LightGBMScorer(feature_indices=all_idx)
        .fit(X_train, y_train, X_early_stop=X_cal, y_early_stop=y_cal)
        .calibrate(X_cal, y_cal)
    )
    results["lightgbm_tabular_plus_graph"] = compute_metrics(y_val, lgb_all.predict_proba(X_val))
    importances = lgb_all.feature_importances(ALL_FEATURES)
    print(
        f"  best_iter: lgb_tab={lgb_tab.model.best_iteration_}, "
        f"lgb_all={lgb_all.model.best_iteration_}"
    )

    # Persist fitted models (gitignored).
    joblib.dump(
        {
            "features": ALL_FEATURES,
            "tabular_features": TABULAR_FEATURES,
            "lr_tab": lr_tab,
            "lr_all": lr_all,
            "lgb_tab": lgb_tab,
            "lgb_all": lgb_all,
        },
        MODEL_DIR / "scorers_phase2.joblib",
    )

    report = {
        "dataset": "IBM AML HI-Small (CDLA-Sharing-1.0, active window Sep 1-10, non-self-loop)",
        "excluded_note": "Sep 11-18 tail excluded (1,108 rows, 655 positives; background halted Sep 10)",
        "splits": {
            "train_days": TRAIN_DAYS,
            "val_cal_days": VAL_CAL_DAYS,
            "val_eval_days": VAL_EVAL_DAYS,
            "sealed_test_days": TEST_DAYS,
            "sealed_test_evaluated": bool(args.eval_test),
        },
        "day_manifest": manifest,
        "val_eval_metrics": results,
        "lightgbm_full_gain_importance": importances,
    }

    if args.eval_test:
        print("\nEvaluating SEALED TEST SET (Sep 9-10)...")
        X_test, y_test = load_days(TEST_DAYS)
        test_res = {
            "rules_v1": compute_metrics(y_test, score_rules_v1_matrix(X_test)[0]),
            "logreg_tabular": compute_metrics(y_test, lr_tab.predict_proba(X_test)),
            "logreg_tabular_plus_graph": compute_metrics(y_test, lr_all.predict_proba(X_test)),
            "lightgbm_tabular": compute_metrics(y_test, lgb_tab.predict_proba(X_test)),
            "lightgbm_tabular_plus_graph": compute_metrics(y_test, lgb_all.predict_proba(X_test)),
        }
        report["sealed_test_metrics"] = test_res

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("\n=== VAL-EVAL SUMMARY (2022-09-08, SEALED TEST UNTOUCHED) ===")
    print(f"{'MODEL':28s} | {'PR-AUC':>7s} | {'ROC-AUC':>7s} | {'BRIER':>8s} | {'ECE':>7s} | {'R@0.5%':>7s} | {'P@0.5%':>7s}")
    for name, m in results.items():
        cap = m["at_review_capacity"]["0.50%"]
        print(
            f"{name:28s} | {m['pr_auc']:7.4f} | {m['roc_auc']:7.4f} | "
            f"{m['brier_score']:8.5f} | {m['ece_10bin']:7.5f} | "
            f"{cap['recall_at_k']:7.4f} | {cap['precision_at_k']:7.4f}"
        )
    print("\nTop 8 LightGBM (full) gain importances:")
    for feat, val in list(importances.items())[:8]:
        print(f"  {feat:26s} {val:.4f}")
    print(f"\nSaved report to {REPORT_PATH}")


if __name__ == "__main__":
    main()
