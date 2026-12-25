# I Tried to Beat One-Time Fraud Holds — Here's Where My Dynamic Policy Won and Lost

*Draft article (Medium / Substack / LinkedIn) — 100% backed by `harshkhamkar26/holdright` (`v1.0.0`).*

When a scammer routes stolen money through a mule account, banks face an ugly trade-off. **Freeze the whole account**, and you trap an innocent shopkeeper's ₹2 lakh savings over a ₹4,000 tainted payment. **Trace it once** with FIFO or Proportional rules, and your hold goes stale as new transfers, complaints, or customer invoices arrive.

For my B.Tech Data Science portfolio, I built **HoldRight** — an open-source research prototype testing one concrete hypothesis: *does an evidence-updating debit hold starting at the multi-rule consensus floor beat static one-time holds?*

Before writing a line of code, I tried to disprove my own novelty. Open-source projects like `Mule-Matrix`, `anupaat`, and `mulenet` already cover FIFO/LIFO/Proportional/LIBR tracing, static floor/ceiling spreads, partial liens, and min-cut targeting, while `PixSim` (`arXiv:2609.30684`) models analyst-capacity queues. What remained untested was **online, event-driven hold resizing** under realistic complaint lag and finite analyst capacity.

### Three traps I hit on real benchmark data
On IBM's synthetic AML dataset (`HI-Small`, 5.08M rows, `CDLA-Sharing-1.0`):
1. **47.6% of rows are out of chronological order**, and the CSV literally names both source and destination columns `Account`.
2. **Days 11–18 are a simulator tail artifact:** benign traffic stops on Sep 10, leaving 1,108 rows with **87%–100% laundering positives**. A naive day split gives fake perfection.
3. **`scale_pos_weight=100` + `average_precision` early stopping broke LightGBM at tree 2**, forcing Platt calibration into a **negative slope (`-0.070`)**. Switching to natural class priors + `binary_logloss` early stopping fixed convergence cleanly.

With strict causal event-time replay (protected by automated future-mutation invariance tests) and an untouched sealed test window (`Sep 9–10`, 845,157 rows):
- Tabular-only LightGBM PR-AUC: **`0.0802`**
- With 11 strictly causal rolling graph features: **`0.4222`** (ROC-AUC **`0.9815`**, Recall@0.5% alerts **`62.16%`**)
- Dropping `day_of_week` (which exploited synthetic weekend volume dips): **`0.4298`**!

### The honest verdict on dynamic holds
On a 42-case mixed synthetic workload (`lag = 30 min`, analyst cap = `15/day`):
- **Starting at the pure consensus floor (`α_init = 0`) lost.** It cut innocent ₹-days by **99.8%** (`44k` vs `19.1M` full freeze) with zero wrong holds, **but gave up 18.4 percentage points of stolen money** (`43.36%` vs `61.79%`). On an adversarial 50/50 commingling case (`hold_gaming_2027`), it intercepted **`0%`**.
- **Cost-weighted HoldRight (`holdright_cost_init`) was the real compromise:** `20.6×` fewer innocent ₹-days than full freeze, `6.1×` fewer than one-time ceiling, `30%` fewer than one-time proportional, and **analyst alert expiry dropped from `73.7%` to `3.3%`** — trading `4.5pp` of interception (`57.29%` vs `61.79%`).
- **And sub-minute deepfake drains broke everything:** when money exits to an opaque VASP in 55 seconds and the complaint arrives at 30 minutes, **no post-complaint hold-sizing math saves more than 10%**.

### Why publishing the losses matters
Anyone can tune a toy simulator until their algorithm wins 100% of the time. Keeping a sealed test set, adding the toughest static baselines (`onetime_prop`, `onetime_ceiling`), documenting RBI excerpt ambiguities (`RBI/2026-27/311`), and reporting where my idea *failed* taught me far more about real fraud engineering than chasing a vanity score.

*Code, Mermaid UML diagrams, SRS/SDD, SHA-256 dataset checksums, and 42 pytest checks:* https://github.com/harshkhamkar26/holdright *(synthetic data only; does not claim RBI compliance).*
