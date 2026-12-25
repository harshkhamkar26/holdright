# Mock Interview Q&A — HoldRight (Strict Mentor Edition)

12 tough questions a senior fraud-risk architect or ML engineer will ask — with concise, honest, evidence-backed answers.

---

### 1. "Wait — isn't partial traced freezing already built in `Mule-Matrix` and `anupaat`?"
**Answer:** Yes. `Mule-Matrix` already computes FIFO/LIFO/Proportional/LIBR and static floor/ceiling spreads, `anupaat` builds partial traced liens, and `mulenet` solves min-cut/knapsack targeting. I explicitly checked their READMEs and licences (`Mule-Matrix` and `mulenet` have no licence, so zero code copied). HoldRight's narrower research question is **online, evidence-updating hold *resizing*** over time under complaint lag and finite analyst capacity.

### 2. "Did your hypothesis actually win?"
**Answer:** **Partially.** Starting at the pure consensus floor (`α_init = 0`) failed on fraud interception — `43.4%` vs `61.8%` for static proportional, and `0%` on `hold_gaming_2027`. The Bayesian cost-odds variant (`holdright_cost_init`) didn't strictly dominate `onetime_prop` either; it traded **`-4.5pp` intercept** (`57.3%` vs `61.8%`) for **`30%` fewer innocent ₹-days** (`20.6×` fewer than full freeze) and **`73.7% → 3.3%` lower analyst alert expiry**.

### 3. "How do you know your 0.4222 PR-AUC on IBM AML isn't data leakage?"
**Answer:** Three structural guarantees: (1) `LabelRecord` is separated from `TransactionEvent`, (2) `CausalFeatureExtractor` computes features strictly from *pre-transaction* rolling state and `EventTimeReplayEngine` blocks future reads — verified by an automated future-mutation SHA-256 digest test in `pytest`, and (3) `Sep 9–10` (`845,157` rows) was sealed untouched during training and calibration.

### 4. "Why did you exclude Sep 11–18 from IBM `HI-Small`?"
**Answer:** Profiling showed background benign traffic halts on Sep 10. Days 11–18 contain only 1,108 leftover rows with **87%–100% laundering positives**. Leaving them in creates a massive simulator-boundary shortcut where any model checking `date >= Sep 11` gets fake ~0.99 PR-AUC.

### 5. "Tell me about one real bug you hit and diagnosed."
**Answer:** Initial LightGBM used `scale_pos_weight=100` with `average_precision` early stopping on 0.10% prevalence. It halted at **tree 2** (`raw_roc=0.3927`), forcing Platt scaling to learn a **negative slope (`-0.070`)**! Switching to natural priors (`scale_pos_weight=1.0`) and `binary_logloss` early stopping fixed convergence (`best_iter=301`, sealed-test PR-AUC `0.4222`).

### 6. "Why did dropping `day_of_week` improve your sealed-test score?"
**Answer:** `HI-Small` weekends (`Sep 3–4`) drop to ~203k tx/day while laundering volume stays ~400/day, doubling the base rate (`0.20%` vs `0.10%`). `day_of_week` took 4.5% gain importance by exploiting that synthetic calendar artifact; dropping it trimmed trees (`301 → 230`) and lifted Val PR-AUC (`0.4565 → 0.4747`) and Test PR-AUC (`0.4222 → 0.4298`).

### 7. "Why integer minor units instead of Python `float`?"
**Answer:** Floating-point drift breaks exact conservation across splits, cycles, and merges. Using currency-aware integer minor units (2 dp fiat, 0 dp JPY, 8 dp BTC; rejecting `float` with `TypeError`) guaranteed zero drift across 100 randomized fuzz trials.

### 8. "Wait — isn't your `ProportionalTracer` shadow ground truth circular against `onetime_prop`?"
**Answer:** Great catch — yes, it favors `onetime_prop` on innocent ₹-days (explaining why `onetime_prop` hit `0` innocent ₹-days at `24h` lag). In a real production evaluation, we should report sensitivity intervals across **FIFO, LIFO, and Proportional** shadow worlds so no single accounting convention dominates silently.

### 9. "How does `deepfake_app_fast_drain` affect your architecture?"
**Answer:** It exposes a fundamental limit of post-settlement holds: if funds exit to an opaque VASP in 55 seconds and the complaint lands at 30 minutes, every post-complaint policy catches ≤10%. Production systems need **pre-settlement velocity brakes** (like PixSim's interdiction layer) *plus* post-settlement resizing.

### 10. "Why use an interpretable Bayesian odds weight instead of Deep RL?"
**Answer:** Under regulatory scrutiny (and `RBI/2026-27/311`), a bank has to explain *why* it held exactly ₹X of a customer's money. `g = (p * c_fn) / (p * c_fn + (1 - p) * c_fp)` is monotonic, deterministic, auditable, and maps cleanly to logged reason codes.

### 11. "Are you claiming HoldRight is RBI-compliant?"
**Answer:** No. `CaseWorkflowEngine` models public `rbi.org.in` excerpts of `RBI/2026-27/311` (7d reply, 7d review, 30d LEA wait / lift day 31, 5-yr para `50(1A)` retention, 30d Nodal Officer grievance SLA). Excerpts differed slightly on whether day-30 anchors on police referral or hold placement, so I kept `lea_timer_anchor` configurable and flagged full PDF review as mandatory before real use.

### 12. "How would you scale this from a laptop prototype to real-time UPI volume?"
**Answer:** Replace single-process Python replay with partitioned Kafka/Redpanda topics keyed by `(bank_id, account_id)` or transaction cluster, move rolling feature state to Redis/Scylla with RocksDB state stores (Flink), persist append-only hash-chained audit logs in PostgreSQL/immutable object storage, and integrate pre-settlement velocity triggers ahead of post-settlement sizing.
