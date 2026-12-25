# ML Model Card — Phase 2 Causal Risk Scoring

**Dataset:** IBM AML `HI-Small` (`CDLA-Sharing-1.0`) — synthetic virtual-world banking/AML transactions (**NOT real Indian UPI**).  
**Report JSON:** [`../reports/phase2_val_metrics.json`](../reports/phase2_val_metrics.json)  
**Reproduce:** `python scripts/train_phase2.py` *(final test remains sealed unless `--eval-test` is passed)*.

---

## 1. Critical Data Hygiene Discoveries

Before training, profiling `HI-Small_Trans.csv` day-by-day caught **two benchmark traps** that ruin naive splits:
1. **Simulator tail artifact (`2022-09-11` → `2022-09-18`):** Background benign traffic **stops on Sep 10**, leaving only 1,108 leftover rows with 655 laundering positives (`87%–100%` positive rate!). **Excluded** from all splits.
2. **Initialization self-loops (`Reinvestment`):** 590,819 non-laundering-dominated self-loops (507k on Day 1 alone). **Excluded** from active splits; only 5 of 4,522 active-window positives were self-loops.

### Strict Temporal Split (Active Window `2022-09-01` → `2022-09-10`, Non-Self-Loop)
| Split | Dates | Rows | Positives | Prevalence | Role |
|---|---|---:|---:|---:|---|
| **Train** | Sep 1 – Sep 6 | `2,696,535` | `2,524` | `0.0936%` | Model fitting |
| **Val-Cal** | Sep 7 | `472,361` | `497` | `0.1052%` | Early stopping + Platt calibration |
| **Val-Eval** | Sep 8 | `472,365` | `539` | `0.1141%` | Model selection & ablation readout |
| **Sealed Test** | Sep 9 – Sep 10 | `845,157` | `954` | `0.1129%` | **UNTOUCHED in Phase 2** (reserved for Phase 7) |

---

## 2. Causal Feature Engineering (Zero Future Leakage)
- `CausalFeatureExtractor` computes **20 features** strictly from pre-transaction state (`9` tabular + `11` causal rolling graph/behavioral features: prior in/out degrees, bounded unique peers, 24h outbound count & inbound sum, dwell time since last inflow, `pair_seen_prior`, `reverse_edge_seen_prior`), **then** updates rolling state.
- Protected by automated future-mutation invariance test in `tests/test_features_and_scoring.py`.

---

## 3. Validation Results (`2022-09-08`, Sealed Test Untouched)

| Model | PR-AUC | ROC-AUC | Brier | ECE (10-bin) | Recall @ 0.5% Alerts | Precision @ 0.5% Alerts |
|---|---:|---:|---:|---:|---:|---:|
| `rules_v1` (zero ML) | `0.0470` | `0.8503` | `0.08758` | `0.26481` | `14.66%` | `3.34%` |
| `logreg_tabular` | `0.0112` | `0.8794` | `0.00113` | `0.00001` | `8.35%` | `1.91%` |
| `logreg_tabular_plus_graph` | `0.0233` | `0.9526` | `0.00117` | `0.00046` | `10.95%` | `2.50%` |
| `lightgbm_tabular` (`best_iter=176`) | `0.0588` | `0.9227` | `0.00112` | `0.00069` | `32.84%` | `7.49%` |
| **`lightgbm_tabular_plus_graph` (`best_iter=301`)** | **`0.4565`** | **`0.9825`** | **`0.00082`** | **`0.00045`** | **`63.27%`** | **`14.44%`** |

### Ablation Key Finding
Adding causal rolling graph features to LightGBM boosted **PR-AUC by 7.76×** (`0.0588` → **`0.4565`**) and doubled **Recall @ 0.5% alert capacity** (`32.84%` → **`63.27%`**, ~127× lift over the `0.114%` base rate).

### Top 8 LightGBM (Full) Gain Importances
`channel_id` (`28.0%`) · `pair_seen_prior` (`13.5%`) · `log_amount_paid` (`11.0%`) · `src_in_count_prior` (`7.8%`) · `src_unique_dst_prior` (`7.1%`) · `dst_unique_src_prior` (`4.8%`) · `day_of_week` (`4.5%`) · `src_out_count_24h` (`3.8%`)

---

## 4. Honest Failure Log & Known Risks
1. **Initial weighted LightGBM collapse (fixed):** Our first run used `scale_pos_weight=100` + `average_precision` early stopping. LightGBM halted prematurely at **tree 2** (`raw_roc=0.3927`), forcing Platt calibration to learn a **negative slope (`-0.070`)**! Switching to natural class priors (`scale_pos_weight=1.0`) + `binary_logloss` early stopping resolved convergence cleanly (`best_iter=301`).
2. **Potential synthetic-calendar shortcut (`day_of_week`, 4.5% gain):** Weekend days in `HI-Small` (Sep 3–4) drop to ~203k tx/day while illicit volume stays steady (~400/day), doubling base rate (`0.20%` vs `0.10%`). Note for Phase 7: run a `no_day_of_week` sensitivity check!
3. **Domain shift:** Do not apply IBM AML `channel_id` weights directly to HoldRight's synthetic UPI-like scam scenarios (different rails and velocities).
4. **Capped hub sets & edge LRU:** `max_degree_track=128` and `max_edge_memory=1.5M` bound RAM on student hardware; exact unbounded degrees could differ slightly on massive hubs.
5. **Single-model risk score ≠ proof of guilt:** Scores only feed HoldRight's cost-weighted disagreement-band policy alongside tracing bounds and human review.
