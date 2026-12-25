# Honest Resume Bullets — HoldRight (`v1.0.0`)

Every number below comes directly from committed artifacts in `harshkhamkar26/holdright`. **Zero fabricated claims, zero live-bank or RBI-compliance exaggeration.**

---

## Option A — 3 Bullets (ML Engineer / Data Science Roles)
- **Built HoldRight**, an event-time fraud debit-hold research prototype (Python, LightGBM, FastAPI, Streamlit, 42 `pytest` checks) enforcing zero future leakage via automated future-mutation digest tests and integer minor-unit ledger accounting.
- **Trained causal AML risk scorers on IBM `HI-Small` (5.08M rows, `CDLA-Sharing-1.0`)**, uncovering a Sep 11–18 simulator tail artifact (87%–100% positives) and 47.6% out-of-order rows; rolling causal graph features raised sealed-test PR-AUC **5.3×** (`0.0802` → `0.4222`, ROC-AUC `0.9815`, Recall@0.5% `62.16%`), improving to **`0.4298`** after ablating a synthetic `day_of_week` shortcut.
- **Evaluated Bayesian cost-weighted hold sizing vs. 5 baselines** across 42 synthetic scenarios and a 1m–24h lag sweep; cut innocent ₹-days **20.6× vs. full freeze** (`19.1M` → `925k`) and analyst alert expiry from **73.7% → 3.3%** (`-4.5pp` intercept trade-off), honestly reporting why pure floor-start holds lose 18.4pp and fail on 55s VASP drains.

---

## Option B — 3 Bullets (Fraud / Risk Analytics / FinTech Roles)
- **Engineered exact FIFO, LIFO & Proportional taint tracers** with zero rounding drift across 100 randomized fuzz trials (splits, merges, cycles) and delayed complaint activation to expose multi-rule disagreement bands on commingled accounts.
- **Modeled operational & regulatory workflows** using a SHA-256 hash-chained append-only `AuditLog`, maker-checker authorization, shift-capped analyst queue (`PixSim`-inspired), and configurable day-7/30/31 & 5-year retention timers mapped to `RBI/2026-27/311` excerpts *(non-compliance prototype)*.
- **Shipped reproducible documentation & UI** — FastAPI REST service, Streamlit investigator explorer, IEEE-style SRS/SDD, 6 diffable Mermaid UML diagrams, and clean-room prior-work/licence audit (`Mule-Matrix`, `anupaat`, `mulenet`, `PixSim`).

---

## Option C — Compact 1-Liner (Tight Resume / LinkedIn Project Card)
- **HoldRight** — Event-time debit-hold prototype with causal LightGBM (`0.4298` sealed-test PR-AUC on IBM AML `HI-Small`), exact FIFO/LIFO/Proportional tracing, hash-chained audit workflow, FastAPI & Streamlit; cut innocent ₹-days **20.6× vs. full freeze** and alert expiry **73.7% → 3.3%** on synthetic benchmarks.
