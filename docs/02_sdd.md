# Software Design Document (SDD) — HoldRight

**Version:** 0.1 (Phase 0 Baseline)  
**Date:** 2026-12-25  
**Status:** Draft — implementation begins after Phase 0 approval  

---

## 1. Architectural Principles

1. **Event-time causality by construction:** `EventTimeReplayEngine` emits one immutable `ReplayEvent` at a time sorted by `(visible_time, sort_priority, event_id)`. Ground-truth `LabelRecord` objects are structurally separated from `TransactionEvent` so downstream tracing, graph features, scoring, and policy modules cannot peek at future rows or target labels.
2. **Exact money arithmetic:** All balances, transfers, taint lots, and hold amounts use currency-aware **integer minor units** (e.g., 2 dp for INR/USD/EUR, 0 dp for JPY, 8 dp for BTC; `float` inputs explicitly rejected with `TypeError`).
3. **Separable policy engine:** `BaseHoldPolicy` exposes one interface so `HoldRightPolicy` and all 5 baselines execute inside the **exact same replay loop** with identical inputs.
4. **Append-only audit trail:** Every hold decision appends an immutable `HoldDecisionRecord` explaining *why* the hold changed—supporting contestability, debugging, and replay verification.
5. **Clean separation of datasets:** IBM AML (`HI-Small`), `AMLSim` sample, and the 7 custom HoldRight scam/adversarial scenario families share one canonical event schema via thin adapters, while evaluation reports keep their metrics strictly separated.

---

## 2. Target Repository Layout

```text
holdright/
├── .github/workflows/ci.yml      # ruff + pytest CI (Phase 0/1)
├── data/
│   ├── README.md                 # Provenance, licences, download steps
│   ├── checksums.sha256          # Integrity hashes of local raw files
│   └── raw/                      # GITIGNORED (third-party data)
├── docs/
│   ├── 01_srs.md
│   ├── 02_sdd.md
│   ├── 03_rbi_mapping.md
│   ├── 04_prior_work_and_licenses.md
│   ├── 05_problem_evolution_and_roadmap.md
│   └── uml/                      # Mermaid UML diagrams (6 views)
├── src/holdright/                # Created from Phase 1 onward
│   ├── domain/                   # Immutable models: Event, Lot, Hold, Case
│   ├── ingestion/                # IBM AML, AMLSim, ScamScenario adapters
│   ├── replay/                   # Chronological event-time engine + lag model
│   ├── features/                 # Time-safe tabular & graph feature builders
│   ├── scoring/                  # rules, logistic regression, LightGBM + calib
│   ├── tracing/                  # FIFO, LIFO, Proportional engines
│   ├── policy/                   # HoldRight + 5 baselines + capacity queue
│   ├── workflow/                 # Case & hold lifecycle state machine
│   ├── eval/                     # Metrics, Pareto curves, adversarial harness
│   ├── api/                      # FastAPI endpoints (Phase 6)
│   └── dashboard/                # Streamlit app (Phase 6)
└── tests/                        # Unit, conservation, leakage & API tests
```

---

## 3. Core Mathematical Design

### 3.1 Tracing Rules & Disagreement Band (per account `a` at event time `t`)
When a confirmed or suspected complaint seeds tainted amount `S` at `(tx_seed, t_report)`, each tracing rule `r ∈ {FIFO, LIFO, PROP}` maintains its own exact tainted balance `B_r(a, t)` subject to `0 ≤ B_r(a, t) ≤ Balance(a, t)`:

- **FIFO (*Clayton's Case*):** Homogeneous lot queue (`deque`). Outflows consume oldest lots first; zero rounding ever.
- **LIFO:** Homogeneous lot stack. Outflows consume newest lots first; zero rounding ever.
- **Proportional (Haircut / *Barlow Clowes*):** Outflow `x` carries exact integer floor `t_out = (x * B_PROP(a)) // Balance(a)`, invariant-checked so `0 <= t_out <= min(x, B_PROP)` and `0 <= B_PROP - t_out <= Balance - x`.
- **Delayed Complaint Replay:** `MultiRuleTracer.activate_case(seed_tx_id)` replays strictly past-seen settled transfers (`visible_time <= current_time`) and then switches to live incremental updates—no future leakage.
- **FX & Self-Loops:** Self-loops are no-ops; FX mismatches raise `ValueError` unless partitioned/converted upstream.

At decision time `t`:
- **Consensus floor:** `L(a, t) = min(B_FIFO(a, t), B_LIFO(a, t), B_PROP(a, t))`
- **Upper bound (ceiling):** `U(a, t) = max(B_FIFO(a, t), B_LIFO(a, t), B_PROP(a, t))`
- **Disagreement band:** `D(a, t) = U(a, t) - L(a, t)`

### 3.2 HoldRight Evidence-Updating Policy (Hypothesis under Test)
Given calibrated mule/fraud probability `p(a, t) ∈ [0, 1]`, account friction/innocent-harm cost `c_fp(a)` (higher for active salary/merchant accounts), and unrecovered-fraud loss cost `c_fn`:

$$\text{target\_hold}(a, t) = \text{clip}\Big(L(a, t) + g(p(a, t), c_{fp}(a), c_{fn}) \cdot D(a, t),\; 0,\; \text{Balance}(a, t)\Big)$$

where `g(·) ∈ [0, 1]` is an interpretable cost-sensitive decision weight (starting with thresholded linear/piecewise Bayes rule so it stays auditable—not an opaque black-box RL agent!).

- **Hysteresis / dead-band:** Only mutate an existing hold if `|target_hold - current_hold| ≥ Δ_min` (prevents churn and analyst spam).
- **Evidence triggers:** `COMPLAINT_REPORTED`, `INBOUND_TRANSFER`, `OUTBOUND_TRANSFER`, `DOWNSTREAM_FLAG`, `CUSTOMER_EXPLANATION`, `BANK_REVIEW_DECISION`, `LEA_DIRECTIVE`, `TIMER_EXPIRED`.
- **Actions:** `INIT_HOLD`, `INCREASE`, `REDUCE`, `MAINTAIN`, `RELEASE`, `ESCALATE`.
- **Fast-drain safeguard ablation:** We explicitly compare `α_init = 0` (pure consensus floor) vs. `α_init > 0` (cost-weighted initial fraction of `D`) to test whether starting low lets too much stolen money escape before evidence arrives!

### 3.3 Five Required Baselines
1. **Full Freeze:** Hold `Balance(a, t)` on any account reachable from the seed complaint.
2. **One-Time FIFO Hold:** Freeze `B_FIFO(a, t_report)` once; do not resize on subsequent events.
3. **One-Time Proportional Hold:** Freeze `B_PROP(a, t_report)` once; do not resize.
4. **One-Time Conservative Ceiling Hold:** Freeze `U(a, t_report)` once; do not resize *(hardest static baseline for intercept vs. friction)*.
5. **Oracle Hindsight:** Knows true synthetic tainted balance at every timestamp *(theoretical upper bound; unreachable in practice)*.

---

## 4. Storage & Audit Schema (Logical)

- `accounts`: `account_id` (pseudonymous), `bank_id`, `account_archetype` (synthetic label kept out of model features where realistic), `created_at`.
- `transactions`: `tx_id`, `event_time`, `from_acct`, `to_acct`, `amount_minor`, `currency`, `channel`, `is_laundering_label` *(held out from replay state!)*.
- `trace_snapshots`: `snapshot_id`, `case_id`, `event_id`, `account_id`, `fifo_minor`, `lifo_minor`, `prop_minor`, `floor_minor`, `ceiling_minor`, `balance_minor`.
- `risk_scores`: `score_id`, `account_id`, `as_of_time`, `model_version`, `raw_score`, `calibrated_prob`, `top_reason_codes`.
- `hold_decisions` *(append-only)*: `decision_id`, `case_id`, `account_id`, `event_id`, `decided_at`, `action`, `prev_hold_minor`, `new_hold_minor`, `reason_code`, `reason_detail`, `policy_version`, `prev_hash`, `entry_hash`.
- `cases`: `case_id`, `status`, `seed_tx_id`, `reported_at`, `notice_sent_at`, `customer_reply_due_at`, `bank_review_due_at`, `lea_escalated_at`, `lea_expiry_due_at`, `approver_role`.

---

## 5. Planned FastAPI Endpoints (Phase 6)

- `GET /health` — service status & dataset/policy metadata
- `GET /cases` — paginated case queue with current hold & SLA countdown
- `GET /cases/{case_id}` — case summary, regulatory timers, status history
- `GET /cases/{case_id}/trail` — graph nodes/edges with FIFO/LIFO/Prop amounts & disagreement band
- `GET /cases/{case_id}/holds` — append-only hold resize timeline with logged reasons
- `POST /simulate/compare` — run HoldRight vs. 5 baselines on a selected synthetic scenario and return metrics + comparison series

---

## 6. Anti-Leakage & Verification Design

1. **Temporal Cutoff Test:** For random cutoff `t0`, mutate all transactions with `t > t0` (amounts, receivers, labels) and assert `trace_snapshots`, `risk_scores`, and `hold_decisions` for `t ≤ t0` are **identical**.
2. **Conservation Property Test (Hypothesis/pytest):** For randomized split/merge/cycle graphs, assert `Σ B_r(acct) + Σ dissipated_r == seed_amount` to the exact integer minor unit.
3. **Rule Sanity Tests:** Hand-crafted toy ledgers where FIFO ≠ LIFO ≠ Proportional (classic commingled account examples) verified manually.
4. **State Machine Tests:** Illegal transitions (e.g., `HOLD_RELEASED → LEA_ESCALATED` without re-opening, or holding without senior approval flag when required) raise explicit domain errors.

---

## 7. Architecture Decision Records (ADRs)

| ADR | Decision | Why | Trade-off |
|---|---|---|---|
| **ADR-001** | Integer minor units instead of `float` | Eliminates drift across thousands of splits/hops | Slightly more explicit allocation code for proportional remainders |
| **ADR-002** | Mermaid UML in Git instead of binary image exports | Diffable in Git PRs, renders natively on GitHub, stays in sync with code | Slightly less pixel-level styling control than Figma/Lucidchart |
| **ADR-003** | Interpretable cost-weighted policy before any RL | Auditable, legally defensible reasons required by banks/regulators | May leave theoretical utility on the table vs. complex RL (future work) |
| **ADR-004** | Local SQLite/DuckDB + Polars instead of Kafka/Neo4j | Fits a single-student laptop, reproducible, zero infra overhead for replay experiments | Not a live distributed streaming system (explicit non-goal) |
| **ADR-005** | Exclude raw datasets from Git; track `checksums.sha256` + script/instructions | Complies with `CDLA-Sharing-1.0`, avoids bloated repo & OneDrive sync issues | Users download datasets once locally |
