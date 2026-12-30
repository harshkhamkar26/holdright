<p align="center">
  <img src="docs/assets/holdright.svg" width="100%" alt="HoldRight — Evidence-Updating Debit-Hold System banner" />
</p>

# HoldRight

> **An evidence-updating debit-hold research prototype** — testing how much disputed money should be held, for how long, and when it should be released or escalated as new evidence arrives.

**Status:** `v1.0.0` — All 7 Phases Complete · `42/42 pytest` passing · Sealed Test Evaluated  
**Live Public Demo:** https://holdright-omega.vercel.app *(Swagger API Docs: https://holdright-omega.vercel.app/api/docs)*  
**Domain:** FinTech · Fraud Risk · Graph Analytics · Sequential Decision Policies  
**Disclaimer:** Built **exclusively on synthetic datasets**. Not connected to live banks, NPCI, I4C, CFCFRMS, or FIU-IND. **Does not claim RBI compliance or live Indian UPI performance.**

---

## Core Question & Honest Verdict

> Stolen money moves rapidly through mule accounts. A full-account freeze blocks innocent savings, and a one-time traced hold goes stale as new evidence arrives.  
> **How much should be held, for how long, and when should it be released?**

- **Starting low at the pure consensus floor (`α_init = 0`) failed on fast theft interception:** `-18.4pp` lower recovery (`43.4%` vs `61.8%`) and `0%` on the 2027–28 `hold_gaming_2027` adversary.
- **Bayesian cost-odds HoldRight (`holdright_cost_init`) shifts the Pareto trade-off:** cuts innocent ₹-days **`20.6×` vs full freeze** (`19.1M` → `925k`), **`6.1×` vs one-time ceiling**, and **`30%` vs one-time proportional**, while dropping analyst alert expiry **`73.7%` → `3.3%`** (`-4.5pp` intercept trade-off).
- **Sub-minute drains defeat *every* post-complaint hold:** on `deepfake_app_fast_drain` (`55s` to opaque VASP, `30m` lag), all policies intercept `≤ 10%`.

---

## Key Measured Results (Real Outputs, Zero Synthetic Fluff)

### 1. Causal Risk Scoring — IBM AML `HI-Small` Sealed Test (`Sep 9–10`, 845,157 rows, `0.1129%` pos)
| Model | Val PR-AUC (`Sep 8`) | Sealed Test PR-AUC | ROC-AUC | Brier | ECE | Recall @ 0.5% |
|---|---:|---:|---:|---:|---:|---:|
| `rules_v1` | `0.0470` | `0.0317` | `0.8591` | `0.09643` | `0.27468` | `13.00%` |
| `logreg_tabular` | `0.0112` | `0.0110` | `0.8850` | `0.00112` | `0.00020` | `8.91%` |
| `logreg_tabular_plus_graph` | `0.0233` | `0.0254` | `0.9557` | `0.00118` | `0.00068` | `11.01%` |
| `lightgbm_tabular` | `0.0588` | `0.0802` | `0.9207` | `0.00108` | `0.00030` | `33.33%` |
| `lightgbm_tabular_plus_graph` | `0.4565` | `0.4222` | `0.9815` | `0.00081` | `0.00016` | `62.16%` |
| **`lightgbm_no_day_of_week`** | **`0.4747`** | **`0.4298`** | `0.9815` | `0.00082` | `0.00030` | **`63.63%`** |

### 2. Hold Policy Benchmark — 42-Case Mixed Workload (`lag = 30m`, Cap = `15/day`)
| Policy | Intercept (%) | Innocent ₹-Days | Wrong Holds | Escalations | Expiry Rate |
|---|---:|---:|---:|---:|---:|
| `full_freeze` | `61.79%` | `19,102,471` | `6` | `114` | `73.7%` |
| `onetime_ceiling` | `61.79%` | `5,666,221` | `6` | `114` | `73.7%` |
| `onetime_prop` | `61.79%` | `1,316,538` | `6` | `114` | `73.7%` |
| `holdright_start_low` | `43.36%` | `44,354` | `0` | `30` | `3.3%` |
| **`holdright_cost_init`** | **`57.29%`** | **`925,355`** | `6` | **`30`** | **`3.3%`** |
| `oracle_hindsight` *(unreachable)* | `61.25%` | `0` | `0` | `0` | `0.0%` |

---

## Problem Evolution (Earlier → HoldRight → 2027–2028)

| Era | Core Problem | Approach / Defense |
|---|---|---|
| **Earlier (Pre-2026)** | Blanket full-account freezes; siloed banks; static high-FP rules; stale one-time holds | Prior work: `MuleHunter.AI`, `Mule-Matrix`, `anupaat`, `mulenet`, `PixSim` |
| **Present (`HoldRight`)** | Rule disagreement on commingled balances; post-hold evidence ignored | Consensus floor + Bayesian cost-odds disagreement band + hash-chained event-driven updates |
| **Upcoming (2027–2028)** | Hold-gaming below floor, sub-minute AI mule swarms, cross-rail off-ramps (CBDC/VASP), deepfake APP scams, DPDP contestability | Stress-tested via `hold_gaming_2027`, `deepfake_app_fast_drain`, lag sweeps, pseudonymous IDs & logged reasons |

---

## Quickstart (Local API, Dashboard & Tests)

```powershell
# 1. Run test suite (42/42 passing; skip rawdata tests if datasets not downloaded)
python -m pytest -m "not rawdata"

# 2. Launch FastAPI backend (http://127.0.0.1:8000/docs)
uvicorn holdright.api:app --app-dir src --reload --port 8000

# 3. Launch Streamlit investigator dashboard (http://localhost:8501)
streamlit run src/holdright/dashboard/app.py
```

---

## Documentation, UML & Career Index

- **Engineering Docs:** [`01_srs.md`](docs/01_srs.md) · [`02_sdd.md`](docs/02_sdd.md) · [`03_rbi_mapping.md`](docs/03_rbi_mapping.md) · [`04_prior_work_and_licenses.md`](docs/04_prior_work_and_licenses.md) · [`05_problem_evolution_and_roadmap.md`](docs/05_problem_evolution_and_roadmap.md) · [`06_ml_model_card.md`](docs/06_ml_model_card.md) · [`07_policy_eval_summary.md`](docs/07_policy_eval_summary.md) · [`08_final_evaluation_report.md`](docs/08_final_evaluation_report.md)
- **Mermaid UML Suite (6 diagrams):** [`docs/uml/README.md`](docs/uml/README.md) ([Use Case](docs/uml/01_use_case.md) · [Component](docs/uml/02_component_architecture.md) · [Class](docs/uml/03_class_domain_model.md) · [Sequence](docs/uml/04_sequence_event_hold.md) · [State](docs/uml/05_state_hold_lifecycle.md) · [Activity](docs/uml/06_activity_policy_decision.md))
- **Career Deliverables:** [Demo Script](docs/career/demo_video_script.md) · [Article Draft](docs/career/technical_article.md) · [Resume Bullets](docs/career/resume_bullets.md) · [Mock Interview Q&A](docs/career/mock_interview_qa.md)
- **Data Provenance & Licences:** [`data/README.md`](data/README.md) (raw data gitignored; SHA-256 hashes in [`data/checksums.sha256`](data/checksums.sha256))

---

## Licences & Credits
- Original source code & docs: **MIT License** ([`LICENSE`](LICENSE))
- IBM AML `HI-Small`: **CDLA-Sharing-1.0** (not redistributed here)
- IBM `AMLSim 20K`: **Apache-2.0** (not redistributed here)
- Zero code copied from unlicensed prior-work repos (`Mule-Matrix`, `mulenet`).

---

*Part of Harsh Khamkar's **Applied AI & Agentic Systems** track — browse [more projects in this topic](https://github.com/harshkhamkar26?tab=repositories&q=topic%3Aapplied-ai) or return to the [GitHub Profile](https://github.com/harshkhamkar26).*
