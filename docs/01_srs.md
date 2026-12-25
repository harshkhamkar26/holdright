# Software Requirements Specification (SRS) — HoldRight

**Version:** 0.1 (Phase 0 Baseline)  
**Date:** 2026-12-25  
**Standard Reference:** IEEE 29148-inspired lightweight SRS  
**Status:** Draft — awaiting Phase 0 approval  

---

## 1. Purpose & Scope

**HoldRight** is a reproducible research prototype and decision-support engine for **evidence-updating debit holds** on suspected fraud/mule funds.

It answers a single operational question:
> **How much disputed money should be held, for how long, and when should it be released or escalated as new evidence arrives?**

### 1.1 In Scope
- Event-time-only replay of synthetic financial transactions (zero future leakage).
- Progressive risk scoring: deterministic rules → calibrated Logistic Regression → calibrated LightGBM with time-safe graph features.
- Parallel fund-tracing attribution under **FIFO**, **LIFO**, and **Proportional** rules with exact conservation arithmetic.
- Evidence-updating debit-hold policy (`floor + risk/cost-priced disagreement band`, resizing on new events with logged reason codes).
- Controlled benchmark against five baselines (`full freeze`, `one-time FIFO`, `one-time proportional`, `one-time conservative ceiling`, `oracle hindsight`) under arrival-lag and fixed analyst-capacity constraints.
- Adversarial stress-tests (split, delay, extra hops, clean-money mixing) and 2027–2028 forward-threat scenarios.
- Case workflow state machine mapped line-by-line to RBI's 27 November 2026 Amendment Directions (`RBI/2026-27/311`, effective 1 July 2027) — **only after verifying the official PDF text in Phase 5**.
- FastAPI backend and Streamlit investigator dashboard showing money trail, hold history, and reason codes.

### 1.2 Explicit Non-Goals
- Freezing or modifying real bank accounts.
- Claiming RBI regulatory compliance or legal admissibility.
- Using real customer PII, live bank feeds, or unconsented personal data.
- Claiming synthetic IBM AML or simulated UPI-like metrics represent live Indian UPI performance.
- Copying source code from unlicensed repositories (e.g., `Mule-Matrix`, `mulenet`).
- Claiming novelty for mule detection, static FIFO/LIFO/proportional/LIBR tracing, partial traced liens, or static min/max rule spreads.

---

## 2. Problem Evolution Summary

| Era | Core Problem | System Response |
|---|---|---|
| **Earlier (Pre-2026)** | Blanket full-account freezes, siloed single-bank tracing, high-FP static rules, stale one-time holds | Prior systems introduced ML mule detection (MuleHunter.AI), partial traced liens (anupaat, Mule-Matrix), min-cut targeting (mulenet), and capacity-aware interdiction simulation (PixSim) |
| **Present (HoldRight)** | Tracing rules disagree on commingled balances; static holds ignore post-hold evidence and time-decay | Consensus floor + risk-priced disagreement band + event-driven `INCREASE` / `REDUCE` / `RELEASE` / `ESCALATE` decisions with immutable reason logs |
| **Upcoming (2027–2028)** | Hold-gaming below consensus floor, AI-orchestrated mule swarms & deepfake APP scams, cross-rail laundering (UPI → wallets/CBDC/crypto), DPDP-era privacy & contestability demands | Stress-test harness for floor-evasion adversaries, arrival-lag sensitivity, finite analyst queues, pseudonymous views, and auditable reason chains |

Full details: [`05_problem_evolution_and_roadmap.md`](05_problem_evolution_and_roadmap.md).

---

## 3. Stakeholders & Actors

| Actor | Role in Prototype |
|---|---|
| **Fraud Investigator / Analyst** | Reviews escalated alerts within finite shift capacity; verifies trail; recommends adjust/release/escalate. |
| **Senior Approver (Bank Officer)** | Approves high-suspicion debit holds or escalations (models maker-checker control). |
| **Account Holder (Simulated)** | Submits explanation and supporting documents within customer-reply window. |
| **Law Enforcement Authority (LEA, Simulated)** | Issues legal directive to maintain/convert hold or lets timeout expire. |
| **Replay & Policy Engine** | Processes chronological events, runs tracing rules, computes risk scores, updates holds, writes audit log. |
| **Researcher / Evaluator** | Runs reproducible benchmarks, ablations, adversarial scenarios, and error analyses. |

---

## 4. Functional Requirements

| ID | Requirement | Phase | Priority |
|---|---|---|---|
| `FR-01` | Ingest synthetic transactions (IBM AML `HI-Small`, `AMLSim` fixture, and separately tagged HoldRight scam scenarios) with schema validation. | 1 | Must |
| `FR-02` | Replay events strictly in `(event_time, tx_id)` order; block any read of events with `t > current_time`. | 1 | Must |
| `FR-03` | Support configurable **reporting/evidence arrival lag** (e.g., 5 min, 2 hr, 24 hr) distinct from transaction time. | 1 | Must |
| `FR-04` | Generate separately labelled scam & benign scenarios (split, delay, extra hops, clean-money mixing, innocent salary/merchant accounts). | 1 | Must |
| `FR-05` | Compute risk scores with three model stages: `rules-v1`, calibrated `LogisticRegression`, calibrated `LightGBM + time-safe graph features`. | 2 | Must |
| `FR-06` | Enforce strict temporal train/validation/untouched-test splits with zero future-edge graph leakage. | 2 | Must |
| `FR-07` | Trace tainted amounts simultaneously using **FIFO**, **LIFO**, and **Proportional** rules with exact integer minor-unit or `Decimal` math. | 3 | Must |
| `FR-08` | Verify rupee/unit conservation on every step (`held + in_accounts + dissipated + clean == seed` within exact precision). | 3 | Must |
| `FR-09` | Compute `consensus_floor = min(FIFO, LIFO, Prop)`, `ceiling = max(FIFO, LIFO, Prop)`, and `disagreement_band = ceiling - floor`. | 4 | Must |
| `FR-10` | Decide hold amount via pluggable policy: `HOLD_INIT`, `INCREASE`, `REDUCE`, `MAINTAIN`, `RELEASE`, or `ESCALATE`, each with a structured reason code and snapshot reference. | 4 | Must |
| `FR-11` | Run **5 baselines** under identical event streams: full freeze, one-time FIFO, one-time proportional, one-time conservative ceiling, and oracle hindsight. | 4 | Must |
| `FR-12` | Simulate **finite analyst review capacity** (shift budget, FIFO/priority queue, alert expiry) and report queue metrics. | 4 | Should |
| `FR-13` | Execute adversarial & 2027–2028 forward-threat suites (hold-gaming, rapid splitting, delayed layering, deepfake-speed APP burst). | 4 | Must |
| `FR-14` | Enforce hold/case lifecycle state machine with configurable regulatory windows mapped against RBI 27 Nov 2026 official PDF text. | 5 | Must |
| `FR-15` | Emit append-only audit log for every hold change, notice, review, escalation, and release (hash-chained optional enhancement). | 5 | Must |
| `FR-16` | Expose REST API (FastAPI) for case list, money trail, hold timeline, policy comparison, and simulation trigger. | 6 | Must |
| `FR-17` | Provide Streamlit dashboard displaying interactive money trail, hold amount over time vs. baselines, disagreement band, and human-readable reason codes. | 6 | Must |
| `FR-18` | Display pseudonymous account IDs (`ACCT-xxxx`) in investigator views; zero PII in UI, API, or repo. | 6 | Should |

---

## 5. Non-Functional Requirements

| ID | Category | Target / Constraint |
|---|---|---|
| `NFR-01` | **Correctness / Conservation** | Zero silent rounding drift; exact `Decimal` or integer minor-unit ledger accounting tested via property/invariant tests. |
| `NFR-02` | **No Leakage** | Automated pytest mutating future transactions (`t > t0`) must produce byte-identical outputs at `t0`. |
| `NFR-03` | **Reproducibility** | Deterministic seeds, pinned dependencies, dataset SHA-256 checksums, and config-driven runs. |
| `NFR-04` | **Auditability** | Every hold mutation stores `(case_id, event_id, old_hold, new_hold, action, reason_code, model_version, trace_snapshot)`. |
| `NFR-05` | **Performance** | Unit/scenario replay suite completes in `< 30 s` locally; `HI-Small` feature/replay benchmark runs cleanly on a student laptop (chunked/Polars/DuckDB if needed). |
| `NFR-06` | **Explainability** | Every non-zero hold and every resize produces deterministic human-readable reasons referencing rule bounds, risk drivers, and cost weights. |
| `NFR-07` | **Privacy & Licensing** | Zero PII; raw datasets gitignored; licences documented in `docs/04_prior_work_and_licenses.md`. |
| `NFR-08` | **Honesty** | Evaluation report publishes confidence intervals / scenario breakdowns and **failure cases** where simpler baselines win. |
| `NFR-09` | **Maintainability** | Modular Python package (`src/holdright/`), type hints, `ruff` + `pytest` CI on GitHub Actions. |
| `NFR-10` | **Regulatory Traceability** | No RBI timeline rule is hard-coded without a citation row in `docs/03_rbi_mapping.md`. |

---

## 6. Metrics & Acceptance Criteria

Primary evaluation metrics (never plain accuracy on imbalanced data!):
1. **Stolen Money Intercepted (%)** — recovered/held tainted value ÷ total stolen value.
2. **Innocent Value-Days Held** — `∑ (innocent_amount_held × duration_days)`.
3. **Wrong-Hold Rate / Count** — holds placed on zero-taint innocent accounts (and merchant/salary accounts separately).
4. **Decision Latency** — time from complaint/trigger event to first hold and final disposition.
5. **Analyst Workload & Expiry Rate** — reviews required per 1,000 events and fraction expiring unreviewed under shift capacity.
6. **ML Quality** — PR-AUC, ROC-AUC (with class prevalence reported), Brier score / calibration curve, recall at fixed review capacity.

**Honest Decision Rule:** HoldRight's dynamic policy is considered *validated* on a scenario family only if it achieves a **strictly better Pareto trade-off** (intercepted stolen value vs. innocent value-days held & analyst load) than **all** static baselines (`FIFO`, `Proportional`, `Ceiling`, `Full Freeze`). Otherwise, the report documents where static rules dominate.
