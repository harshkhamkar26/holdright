# Phase 4 Evaluation Summary — Does HoldRight Beat Static Holds?

**Raw JSON:** [`../reports/phase4_policy_benchmark.json`](../reports/phase4_policy_benchmark.json)  
**Reproduce:** `python scripts/run_phase4_benchmark.py`  
**Important Caveat:** All results below are on **HoldRight's 42-case synthetic scenario suite** (6 seeds × 7 families, NOT real Indian UPI). Shadow ground truth uses `Proportional` mixing over executed transfers; risk probabilities come from causal `rules-v1` (zero fraud-label leakage; `c_fp` uses only observable KYC tiers).

---

## 1. Headline Result (42-Case Mixed Workload, `lag = 30 min`, Analyst Cap = `15/day`)

| Policy | Weighted Intercept (%) | Innocent ₹-Days Held | Wrong Holds (Clean Accts) | Hold Changes | Escalations | Queue Expiry Rate |
|---|---:|---:|---:|---:|---:|---:|
| `full_freeze` | `61.79%` | `19,102,471` | `6` | `114` | `114` | `73.7%` |
| `onetime_ceiling` | `61.79%` | `5,666,221` | `6` | `114` | `114` | `73.7%` |
| `onetime_fifo` | `54.48%` | `4,006,134` | `0` | `102` | `102` | `70.6%` |
| `onetime_prop` | `61.79%` | `1,316,538` | `6` | `114` | `114` | `73.7%` |
| **`holdright_start_low` (`α_init=0`)** | **`43.36%`** | **`44,354`** | **`0`** | `114` | **`30`** | **`3.3%`** |
| **`holdright_cost_init` (Bayesian odds)** | **`57.29%`** | **`925,355`** | `6` | `126` | **`30`** | **`3.3%`** |
| `oracle_hindsight` *(unreachable upper bound)* | `61.25%` | `0` | `0` | `114` | `0` | `0.0%` |

*(Why does `oracle_hindsight` intercept `61.25%` vs `full_freeze` `61.79%`? Because `oracle` refuses to hold clean `innocent_merchant` shops holding `₹3,636` of commingled tainted funds — `6 × ₹3,636 ≈ 0.54%` of total seed!)*

---

## 2. Honest Verdict on Our Hypothesis

**Does starting at the pure consensus floor (`α_init = 0`) win? NO — for fast fraud interception.**
- `holdright_start_low` slashes innocent ₹-days by **99.8%** vs `full_freeze` (`44k` vs `19.1M`) with **0 wrong holds** and **3.3% queue expiry**, **BUT** it gives up **18.4 percentage points** of intercepted stolen money (`43.36%` vs `61.79%`).
- On **`hold_gaming_2027`**, exact 50/50 commingling collapses the consensus floor to `₹0` → `holdright_start_low` intercepts **`0%`**!

**Does `holdright_cost_init` (Bayesian cost-odds band from event 1) beat every static baseline? PARTIALLY — it shifts the Pareto trade-off, it does NOT dominate strictly.**
- **vs `full_freeze`:** `20.6×` fewer innocent ₹-days (`925k` vs `19.1M`), `22×` lower alert expiry (`3.3%` vs `73.7%`), at `-4.5pp` intercept (`57.29%` vs `61.79%`).
- **vs `onetime_ceiling`:** `6.1×` fewer innocent ₹-days (`925k` vs `5.67M`), `22×` lower alert expiry (`3.3%` vs `73.7%`), at `-4.5pp` intercept.
- **vs `onetime_prop` (hardest simple baseline):** `30%` fewer innocent ₹-days (`925k` vs `1.32M`) and **70.4pp lower analyst expiry** (`3.3%` vs `73.7%`), at `-4.5pp` intercept — **AND at `24h` lag**, `onetime_prop` actually reaches **`0` innocent ₹-days** under the proportional ground-truth assumption! *(Crucial reminder: that's partly because `shadow_gt` uses proportional mixing — under a LIFO or FIFO true world, `onetime_prop` would show substantial innocent ₹-days!)*

---

## 3. Complaint-Lag Sweep (`1 min` → `24 hr`)

| Complaint Lag | `full_freeze` | `onetime_prop` | `onetime_ceiling` | `holdright_start_low` | `holdright_cost_init` |
|---:|---:|---:|---:|---:|---:|
| **`1 min`** | `73.2%` (`7.72M d`) | `68.4%` (`4.85M d`) | `68.7%` (`6.23M d`) | `57.8%` (`510k d`) | `64.1%` (`926k d`) |
| **`5 min`** | `69.5%` (`7.72M d`) | `66.8%` (`3.51M d`) | `68.4%` (`6.31M d`) | `53.2%` (`711k d`) | `63.2%` (`952k d`) |
| **`30 min`** | `61.8%` (`19.10M d`) | `61.8%` (`1.32M d`) | `61.8%` (`5.67M d`) | `43.4%` (`44k d`) | `57.3%` (`925k d`) |
| **`2 hr`** | `61.8%` (`18.96M d`) | `61.8%` (`1.32M d`) | `61.8%` (`5.64M d`) | `43.4%` (`44k d`) | `57.3%` (`920k d`) |
| **`24 hr`** | `61.8%` (`16.49M d`) | `61.8%` (`0 d`*) | `61.8%` (`4.57M d`) | `40.4%` (`37k d`) | `57.3%` (`804k d`) |

**Key operational lesson:** On **`deepfake_app_fast_drain`** (`55s` drain to opaque VASP), *every* post-complaint policy fails at `30m` lag (`10%` static, `8%` `holdright_cost_init`, `5%` `holdright_start_low`). **Hold-sizing cannot rescue funds that already exited the banking rail** — faster reporting and pre-settlement interdiction matter more than resizing rules!

---

## 4. Subtle Diagnostic Note (No-Reply Ablation)
When disabling `CUSTOMER_EXPLANATION` events, `holdright_start_low` dropped from `44,354` innocent ₹-days to **`0.0`**. Why? On `innocent_merchant`, the merchant's Day-1 reply triggered a policy re-evaluation across all touched accounts in the case — including `ACCT-M01`, transitioning `M01` from `α_init = 0` to cost-weighted `g > 0` and temporarily holding a slice of `M01`'s clean ₹5k opening balance! That is real dynamic behavior (not leakage) and highlights why per-account trigger scoping matters.

---

## 5. Summary of Where Each Policy Wins
- **Maximum theft interception (ignoring friction):** `full_freeze` / `onetime_ceiling` / `onetime_prop` (all `61.8%` at 30m lag).
- **Lowest innocent harm & zero wrong holds:** `holdright_start_low` (`0` wrong holds, `44k` ₹-days, `3.3%` queue expiry) — *only viable if you accept ~18pp lower recovery or add pre-settlement velocity stops*.
- **Balanced operational compromise under fixed analyst capacity:** `holdright_cost_init` (`57.3%` intercept, `925k` ₹-days, `3.3%` expiry vs `73.7%` for every static baseline).
