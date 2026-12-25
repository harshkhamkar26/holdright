# HoldRight — 2:45 Demo Video Script

**Target audience:** Fraud-risk hiring managers, ML engineering recruiters, fintech founders  
**Tools:** Terminal + Streamlit dashboard (`streamlit run src/holdright/dashboard/app.py`) + GitHub repo

---

- **0:00–0:20 · Hook & Problem**  
  *Screen:* GitHub repo `harshkhamkar26/holdright` README (`Problem Evolution` table).  
  *Say:* "When stolen money hits a mule account, banks have two bad defaults: freeze the whole account and lock up an innocent shopkeeper's ₹2 lakh savings over ₹4,000, or apply a one-time traced hold that goes stale the moment money moves again. HoldRight tests a focused question: **how much should be held, for how long, and when should it be released or escalated?**"

- **0:20–0:45 · Prior Work & Honest Scope**  
  *Screen:* `docs/04_prior_work_and_licenses.md` + `README.md` disclaimer.  
  *Say:* "Before writing code, I checked prior work — `Mule-Matrix`, `anupaat`, `mulenet`, and `PixSim`. Static tracing and floor/ceiling comparison already exist. HoldRight doesn't re-claim them; it tests **online, evidence-updating hold sizing** on synthetic data only, with zero RBI compliance claims."

- **0:45–1:25 · Live Demo: `hold_gaming_2027` & `innocent_merchant`**  
  *Screen:* Streamlit Tab 1 (`Money Trail & Disagreement Band`). Select **`hold_gaming_2027`**, lag `30m`.  
  *Say:* "Here's a 2027–28 adversarial pattern: ₹50k dirty plus ₹50k clean, then ₹50k withdrawn. FIFO says ₹0 left, Proportional says ₹25k, LIFO says ₹50k. The consensus floor collapses to **zero**. Now switch to `innocent_merchant`: the shop holds ₹2.34 lakh, only ₹0–₹4k is disputed — full freeze locks ₹2.3 lakh of innocent cash."

- **1:25–1:55 · Audit Chain & Live Baseline Comparison**  
  *Screen:* Tab 2 (`Hold History & Reasons`) showing `VALID` SHA-256 chain + Tab 3 (`Policy vs 5 Baselines`).  
  *Say:* "Every resize is logged in a SHA-256 hash-chained audit trail with exact reason codes. And here's the honest benchmark across 42 cases: **starting low at the floor fails on theft interception** (43% vs 62%), while cost-weighted HoldRight cuts innocent rupee-days **20.6× vs full freeze** and drops analyst alert expiry from **73.7% to 3.3%**, trading **4.5 percentage points** of interception."

- **1:55–2:25 · Real Data Hygiene & Sealed-Test ML**  
  *Screen:* Tab 4 (`RBI Timeline & Benchmarks`) + `docs/08_final_evaluation_report.md`.  
  *Say:* "On IBM AML's 5.08 million rows, profiling caught a Sep 11–18 simulator tail artifact (87–100% positives) and 47.6% out-of-order rows. On our untouched sealed test set, adding strictly causal graph features pushed LightGBM PR-AUC from **0.0802 to 0.4222** — and dropping `day_of_week` actually pushed it higher to **0.4298**."

- **2:25–2:45 · Close & Next Steps**  
  *Screen:* `docs/uml/05_state_hold_lifecycle.md` + `tests/` (`42 passed`).  
  *Say:* "42 automated tests verify zero future leakage, exact conservation to the paisa, and RBI/2026-27/311 excerpt-mapped timers. Code, UML, data licences, and honest failure logs are all on GitHub."
