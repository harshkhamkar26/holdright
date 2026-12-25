# Final Evaluation Report — HoldRight (`v1.0.0`)

**Repository:** https://github.com/harshkhamkar26/holdright  
**Test Suite:** `42/42 pytest passed` (unit, anti-leakage, 100-trial fuzz conservation, workflow boundary, FastAPI `TestClient`, real-data integration)  
**Primary Raw Reports:** [`phase2_val_metrics.json`](../reports/phase2_val_metrics.json) · [`phase4_policy_benchmark.json`](../reports/phase4_policy_benchmark.json) · [`phase7_final_test_metrics.json`](../reports/phase7_final_test_metrics.json)

> [!IMPORTANT]
> All experiments use **synthetic datasets** (IBM AML `HI-Small` under `CDLA-Sharing-1.0`, IBM `AMLSim 20K` under `Apache-2.0`, and HoldRight's 7 separately labelled INR scenario families). **Not real Indian UPI data. No PII. Does not claim RBI compliance.**

---

## 1. Core Question & Honest Verdict

**Question:** *When stolen money moves through commingled mule accounts, how much should be held, for how long, and when should it be released or escalated as new evidence arrives?*

**Hypothesis tested:** Starting at the multi-rule tracing consensus floor (`min(FIFO, LIFO, Proportional)`) and updating the disagreement band with risk score and cost beats static one-time traced holds.

**Honest Verdict:**
1. **Pure start-low (`α_init = 0`) is REJECTED for fast-fraud interception:** It cuts innocent ₹-days by **99.8%** (`44k` vs `19.1M` full freeze) with **0 wrong holds**, **but gives up 18.4pp of stolen-money interception** (`43.36%` vs `61.79%`) — and intercepts **`0%`** against the 2027–28 `hold_gaming_2027` adversary!
2. **Bayesian cost-odds HoldRight (`holdright_cost_init`) shifts the Pareto frontier, without strictly dominating `onetime_prop`:** Cuts innocent ₹-days **20.6× vs `full_freeze`**, **6.1× vs `onetime_ceiling`**, and **30% vs `onetime_prop`**, while slashing analyst alert expiry from **`73.7%` → `3.3%`** (`cap = 15/day`) — at a **`-4.5pp` intercept trade-off** (`57.29%` vs `61.79%`).
3. **Speed beats sizing on sub-minute drains:** On `deepfake_app_fast_drain` (`55s` drain to opaque VASP, `30m` complaint lag), *every* post-complaint policy fails (`10%` static, `8%` cost-init, `5%` start-low).

---

## 2. Prior-Work & Novelty Summary
See [`04_prior_work_and_licenses.md`](04_prior_work_and_licenses.md). Not claimed as new: mule detection (`MuleHunter.AI`), static FIFO/LIFO/Proportional/LIBR + floor/ceiling comparison (`Mule-Matrix`, unlicensed — zero code copied), partial liens (`anupaat`, MIT), min-cut/knapsack targeting (`mulenet`, unlicensed — zero code copied), and capacity-constrained pre-settlement interdiction (`PixSim`, `arXiv:2609.30684`).

---

## 3. Data Hygiene Traps Caught on IBM AML `HI-Small` (5,078,345 rows)
1. **Duplicate CSV header `Account`** (positional rename + `bank_id:acct_num` scoping).
2. **`2,418,736` out-of-order rows (`47.6%`)** (causal sort by `(visible_time, orig_row_id)`).
3. **Sep 11–18 simulator tail artifact** (`1,108` rows, `87%–100%` positive rate — excluded).
4. **Initialization self-loops** (`591,212` total; `507k` on Day 1 alone — excluded).
5. **Multi-currency & 6-decimal BTC amounts** (currency-aware exact minor units; FX mismatch rejected by conservation tracers).

---

## 4. Sealed Test ML Results (`2022-09-09` → `2022-09-10`, 845,157 rows, 954 positives, `0.1129%`)

Evaluated **strictly once** on frozen Phase 2 models (zero test tuning):

| Model | Val-Eval PR-AUC (`Sep 8`) | Sealed Test PR-AUC (`Sep 9–10`) | Sealed Test ROC-AUC | Brier | ECE (10-bin) | Recall @ 0.5% Alerts | Precision @ 0.5% Alerts |
|---|---:|---:|---:|---:|---:|---:|---:|
| `rules_v1` | `0.0470` | `0.0317` | `0.8591` | `0.09643` | `0.27468` | `13.00%` | `2.93%` |
| `logreg_tabular` | `0.0112` | `0.0110` | `0.8850` | `0.00112` | `0.00020` | `8.91%` | `2.01%` |
| `logreg_tabular_plus_graph` | `0.0233` | `0.0254` | `0.9557` | `0.00118` | `0.00068` | `11.01%` | `2.48%` |
| `lightgbm_tabular` | `0.0588` | `0.0802` | `0.9207` | `0.00108` | `0.00030` | `33.33%` | `7.52%` |
| `lightgbm_tabular_plus_graph` | `0.4565` | `0.4222` | `0.9815` | `0.00081` | `0.00016` | `62.16%` | `14.03%` |
| **`lightgbm_no_day_of_week`** *(sensitivity check)* | **`0.4747`** | **`0.4298`** | `0.9815` | `0.00082` | `0.00030` | **`63.63%`** | **`14.36%`** |

*(The `no_day_of_week` sensitivity check confirmed our Phase 2 model-card suspicion: `day_of_week` exploited synthetic weekend volume drops; removing it improved **both** Val PR-AUC `+0.0182` and Sealed Test PR-AUC `+0.0076` — and lifted Recall@0.5% from `62.16%` → `63.63%` — with `230` trees instead of `301`!)*

---

## 5. Multi-Rule Tracing Conservation & Policy Benchmark Summary
- **Conservation:** `0` minor-unit drift across all 7 scenarios and **100 randomized fuzz trials** (splits, merges, cycles, off-ramps) for FIFO, LIFO, and Proportional simultaneously.
- **42-Case Mixed Workload (`lag = 30m`, Analyst Cap = `15/day`):**
  - `full_freeze`: `61.79%` intercept · `19.10M` innocent ₹-days · `73.7%` queue expiry
  - `onetime_ceiling`: `61.79%` intercept · `5.67M` innocent ₹-days · `73.7%` queue expiry
  - `onetime_prop`: `61.79%` intercept · `1.32M` innocent ₹-days · `73.7%` queue expiry
  - `holdright_start_low`: `43.36%` intercept · `44k` innocent ₹-days · `0` wrong holds · `3.3%` queue expiry
  - `holdright_cost_init`: `57.29%` intercept · `925k` innocent ₹-days · `3.3%` queue expiry

---

## 6. Key Failure Log & Lessons
1. **LightGBM tree-2 collapse:** `scale_pos_weight=100` + `average_precision` early stopping stopped at tree 2 (`raw_roc=0.3927`, Platt slope `-0.070`); natural priors + `binary_logloss` early stopping fixed convergence cleanly.
2. **Start-low floor vulnerability:** `hold_gaming_2027` proves exact 50/50 commingling collapses consensus floor to `₹0`.
3. **Cross-rail & sub-minute drain gap:** post-complaint debit holds cannot recover funds that exited to opaque VASPs in `< 60s`.
4. **Synthetic calendar shortcut:** `day_of_week` hurt out-of-time generalization slightly; always ablate calendar features on synthetic benchmarks.
5. **Ground-truth sensitivity:** `shadow_gt` uses `Proportional` mixing — under a FIFO/LIFO true world, `onetime_prop` would carry higher innocent ₹-days.

---

## 7. Next Upcoming Problems (2027–2028) & Future Work
- Cross-rail continuation across UPI, wallets, e-Rupee CBDC, and VASPs
- Real-time **pre-settlement velocity brakes** paired with HoldRight's post-settlement sizing
- Inspecting full paginated PDF of `RBI/2026-27/311` (confirming exact day-30 `police_reference` vs `hold_date` anchor)
- Multi-world ground-truth evaluation (averaging shadow truth over FIFO, LIFO, and Proportional!)
- Replacing `rules-v1` inside the scenario simulator with an Indian-rail-calibrated risk scorer (no synthetic IBM `channel_id` domain shift).
