# HoldRight

> **An evidence-updating debit-hold system** — studying how much disputed money should be held, for how long, and when it should be released or escalated as new evidence arrives.

**Status:** Phase 6 Complete (FastAPI REST API + Streamlit Investigator Dashboard; 42/42 `pytest`) — awaiting Phase 7 (final evaluation report, career assets & GitHub profile update)  
**Domain:** FinTech · Fraud Risk · Graph Analytics · Sequential Decision Policies  
**Disclaimer:** Research and engineering prototype built **exclusively on synthetic datasets**. Not connected to live banks, NPCI, I4C, CFCFRMS, or FIU-IND. **Does not claim RBI compliance or real-world Indian UPI performance.**

---

## Core Question

> Stolen money moves rapidly through mule accounts. A full-account freeze harms innocent customers, and a one-time traced hold can become stale as new evidence arrives.  
> **How much should be held, for how long, and when should it be released?**

---

## Why HoldRight? (Problem Evolution at a Glance)

| Era | Core Problem | Dominant Approach | Gap / Next Failure Mode |
|---|---|---|---|
| **Earlier (Pre-2026)** | Blanket full-account freezes over a tiny disputed credit; siloed banks; static rule alerts with high false positives | Post-complaint manual freezes, static FIFO *or* proportional liens, detection-only scoring | Innocent salary/merchant accounts locked for weeks; one-time holds go stale when funds keep moving or new facts arrive |
| **Present (HoldRight Hypothesis)** | Tracing rules (FIFO / LIFO / Proportional) disagree on commingled accounts; one-time holds ignore subsequent evidence | **Consensus floor + risk-priced disagreement band + event-driven hold resizing** (increase / reduce / release / escalate) with logged reasons and bounded timelines | **Unproven:** if mule accounts drain in minutes while evidence arrives in hours/days, starting low may let too much stolen money escape |
| **Upcoming (2027–2028)** | Adversarial "hold-gaming" (splitting/timing below consensus floor), AI-automated mule swarms & deepfake APP scams, cross-rail laundering (UPI → wallets/CBDC/VASP), DPDP-era privacy & contestability of algorithmic holds | Planned stress-tests: adversarial policy-evasion agents, arrival-lag sweeps, finite analyst-capacity queues, immutable explainable audit logs & pseudonymous case views | Cross-institution shared telemetry and legally binding inter-bank tracing remain unsolved without institutional rails |

See full analysis in [`docs/05_problem_evolution_and_roadmap.md`](docs/05_problem_evolution_and_roadmap.md).

---

## Honest Novelty Position

**Already built by others (not claimed as new):**
- Mule-account detection (incl. RBIH's MuleHunter.AI)
- FIFO, LIFO, Proportional, and LIBR tracing + static floor/ceiling rule comparison ([Mule-Matrix](https://github.com/dhruv-socials/Mule-Matrix))
- Partial traced liens and proportional restitution ([anupaat](https://github.com/dhanushkonduru/anupaat))
- Time-respecting traversal + min-cut / knapsack freeze targeting ([mulenet](https://github.com/shubhshubhani/mulenet))
- Pre-settlement instant-payment interdiction under analyst capacity ([PixSim, arXiv:2609.30684](https://arxiv.org/abs/2609.30684))

**Narrow hypothesis being tested (not yet proven):**
Does an **online, event-driven debit-hold lifecycle policy** (starting at the multi-rule consensus floor and pricing the disagreement band via calibrated risk score + asymmetric cost, then updating on each new event) outperform **one-time FIFO**, **one-time proportional**, **one-time conservative ceiling**, and **full freeze** under realistic arrival lag and fixed analyst capacity?

If it loses against a simpler baseline, we will report that honestly.

---

## Documentation & UML Index

### Software Documentation
- [`docs/01_srs.md`](docs/01_srs.md) — Software Requirements Specification (SRS)
- [`docs/02_sdd.md`](docs/02_sdd.md) — Software Design Document (SDD) & ADRs
- [`docs/03_rbi_mapping.md`](docs/03_rbi_mapping.md) — RBI 27 Nov 2026 (`RBI/2026-27/311`) SOP verification matrix *(pending official PDF check)*
- [`docs/04_prior_work_and_licenses.md`](docs/04_prior_work_and_licenses.md) — Prior-work audit, licence matrix & clean-room rules
- [`docs/05_problem_evolution_and_roadmap.md`](docs/05_problem_evolution_and_roadmap.md) — Past → Present → 2027–2028 threats & phased roadmap
- [`docs/06_ml_model_card.md`](docs/06_ml_model_card.md) — Phase 2 causal ML model card, ablation table, failure log & caveats
- [`docs/07_policy_eval_summary.md`](docs/07_policy_eval_summary.md) — Phase 4 honest benchmark (HoldRight vs 5 baselines, lag sweep & failures)
- [`data/README.md`](data/README.md) — Dataset provenance, download instructions, licences & checksums

### UML Diagrams (Mermaid — renders natively on GitHub)
- [`docs/uml/README.md`](docs/uml/README.md) — Diagram index
  - [Use Case Diagram](docs/uml/01_use_case.md)
  - [Component & Architecture Diagram](docs/uml/02_component_architecture.md)
  - [Class / Domain Model Diagram](docs/uml/03_class_domain_model.md)
  - [Sequence Diagram — Event-to-Hold Update](docs/uml/04_sequence_event_hold.md)
  - [State Machine — Hold & Case Lifecycle](docs/uml/05_state_hold_lifecycle.md)
  - [Activity Diagram — Disagreement-Band Policy](docs/uml/06_activity_policy_decision.md)

### Original Proposal
- [`Project_02_financial_fraud_intelligence_system.md`](Project_02_financial_fraud_intelligence_system.md)

---

## Phase Roadmap

| Phase | Deliverable | Status |
|---|---|---|
| **0** | Repo setup, SRS/SDD, UML suite, prior-work & licence audit, dataset download & checksums | **Done** |
| **1** | Event-time replay engine, anti-leakage tests, IBM AML loader & 7 scam/adversarial scenarios | **Done (16/16 pytest)** |
| **2** | Risk scoring (`rules` → `logistic regression` → `LightGBM + time-safe graph features`), temporal splits | **Done (19/19 pytest; Val PR-AUC 0.4565)** |
| **3** | FIFO, LIFO, Proportional tracing engines with exact minor-unit conservation tests | **Done (25/25 pytest; 0 drift)** |
| **4** | Hold-update policy + 5 baselines + analyst-capacity simulator + adversarial & 2027–2028 stress tests | **Done (31/31 pytest; honest report)** |
| **5** | Case workflow mapped to RBI/2026-27/311 excerpts (effective 1 Jul 2027) | **Done (maker-checker, timers, para 50(1A))** |
| **6** | FastAPI backend + Streamlit dashboard (money trail, hold history, logged reasons) | **Done (42/42 pytest)** |
| **7** | Final evaluation report, demo video script, technical article, honest resume bullets, interview Qs & GitHub profile README update | **Next** |

---

## Quickstart (Local API & Dashboard)

```powershell
# 1. Run test suite (skip rawdata tests if datasets not downloaded)
python -m pytest -m "not rawdata"

# 2. Launch FastAPI backend (http://127.0.0.1:8000/docs)
uvicorn holdright.api:app --app-dir src --reload --port 8000

# 3. Launch Streamlit investigator dashboard (http://localhost:8501)
streamlit run src/holdright/dashboard/app.py
```

---

## Data & Licences

Raw datasets are **not committed** to this repository (excluded via `.gitignore`).
- Original source code & docs: **MIT License** ([`LICENSE`](LICENSE)).
- **IBM AML-Data (`HI-Small`)**: **CDLA-Sharing-1.0** — synthetic virtual-world bank/AML data (NOT Indian UPI).
- **IBM AMLSim sample (`20K_cycle200`)**: **Apache-2.0** — tiny synthetic fixture for fast tests/sanity checks.
