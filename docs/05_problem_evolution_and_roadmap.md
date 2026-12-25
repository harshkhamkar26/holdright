# Problem Evolution (Past → Present → 2027–2028) & Phased Roadmap

This document tracks **three horizons**:
1. **Problems faced earlier** (why status-quo holds failed victims and innocent users).
2. **HoldRight's solution & falsifiable hypothesis** (what we are building and how it could fail).
3. **Upcoming problems in the next 1–2 years (2027–2028)** (what breaks next, and how we stress-test for it now).

---

## 1. Evolution Matrix

| Dimension | Earlier Problems (Pre-2026) | HoldRight's Current Solution (2026 Hypothesis) | Next Upcoming Problems (2027–2028) & Planned Defenses |
|---|---|---|---|
| **Freeze Granularity** | Full-account blanket freezes lock innocent salary/merchant savings (e.g., ₹2L frozen over a ₹4K disputed hop). | Partial debit hold bounded by traced balances; separates consensus floor from disagreement band. | **Hold-gaming / micro-structuring:** Fraudsters deliberately mix & time transfers so FIFO and LIFO disagree maximally, shrinking the consensus floor to ≈0. **Defense:** Adversarial evasion suite + `α_init` sweep + risk-priced band test. |
| **Temporal Freshness** | One-time post-complaint holds go stale the moment money splits further, gets reversed, or innocent explanations arrive. | Event-driven replay updates holds on every new event (`INCREASE` / `REDUCE` / `RELEASE` / `ESCALATE`) with dead-band hysteresis. | **Sub-minute AI-automated mule swarms:** Autonomous scripts & instant rails drain multi-hop layers in seconds—faster than human complaints or bank reviews arrive. **Defense:** Arrival-lag sweep (`5 min` → `2 hr` → `24 hr`) + honest reporting of fast-drain escape loss. |
| **Tracing Ambiguity** | Picking a single rule (only FIFO or only proportional) silently hides huge variance on commingled accounts. | Compute FIFO, LIFO & Proportional simultaneously; expose explicit `disagreement_band = ceiling - floor`. | **Cross-rail laundering (UPI → wallets → CBDC / e-Rupee / VASP):** Breaks single-ledger tracing continuity and introduces blind "off-ramp" gaps. **Defense:** Explicit `OPAQUE_OFFRAMP` stop nodes & uncertainty expansion when funds cross untracked rails. |
| **Risk Scoring & Leakage** | Offline ML models trained with full-graph features cheat via future edges; static rules drown teams in false positives. | Strict event-time replay + automated future-mutation leakage test + calibrated `rules → LogReg → LightGBM + time-safe graph`. | **Deepfake & APP (Authorized Push Payment) scams:** Authentic-looking voice/video coercion produces "normal" sender behavior, bypassing device/account anomaly signals. **Defense:** Test scenario family where *originating sender* appears clean and risk emerges only from downstream fan-out/velocity. |
| **Operations & Regulation** | Indefinite holds with no clear SLA, poor audit trails, and unmodeled analyst bottlenecks leading to alert expiry. | Bounded case state machine (to be verified against `RBI/2026-27/311`, effective 1 Jul 2027), finite analyst-capacity queue, append-only reason logs. | **Algorithmic contestability & DPDP-era privacy:** Customers and courts challenge automated holds ("why *this* exact ₹X?"), while banks cannot share raw PII freely. **Defense:** Pseudonymous IDs (`ACCT-xxxx`), deterministic human-readable reason codes, and zero black-box RL hold amounts. |

---

## 2. Biggest Weaknesses to Attack Early (Mentor Check)

1. **Speed mismatch can falsify "start low":** If funds vanish in 2 minutes and complaints arrive in 45 minutes, a low starting hold may simply lose more stolen money than a static proportional or ceiling hold. **We must test this honestly instead of tuning it away.**
2. **Synthetic-data gap:** IBM AML is multi-day laundering, not Indian UPI. Custom scam scenarios can accidentally bake in assumptions that favor HoldRight. **Mitigation:** separate reports + parameterized adversary + neutral innocent archetypes.
3. **Missing the toughest simple baseline:** Beating "full freeze" is trivial. The real bar is beating **one-time proportional** *and* **one-time conservative ceiling** on Pareto efficiency **plus** analyst workload.

---

## 3. Product Name Recommendation

| Name | Verdict | Rationale |
|---|---|---|
| **HoldRight** | **Recommended (Primary)** | Already in the brief, plain English, memorable to recruiters & regulators, states the exact thesis ("hold the right amount, for the right time"). |
| **BoundHold** | Strong runner-up | Emphasizes bounding holds between tracing-rule consensus floor and ceiling. |
| **DeltaHold** | Runner-up (quant feel) | Signals incremental evidence-updating adjustments (`Δhold`). |
| **SamyakHold** | Runner-up (India fintech feel) | *Samyak* = balanced/proportionate — resonates with RBI's proportionality goal. |

---

## 4. Phased Build & Approval Gate

Each phase delivers: **Goal → Design → Tasks → Code → Tests → "Done when"** and pauses for approval.

- **Phase 0 (Current):** Repo + GitHub sync, SRS, SDD, RBI mapping stub, prior-work/licence audit, problem evolution doc, 6 Mermaid UML diagrams, dataset download & SHA-256 checksums.
- **Phase 1:** Event-time replay engine, anti-leakage tests, IBM AML loader, separate scam scenario generator.
- **Phase 2:** Risk scoring (`rules` → `LogReg` → `LightGBM + time-safe graph features`), temporal split, untouched test set.
- **Phase 3:** FIFO, LIFO, Proportional tracing engines + exact conservation property tests.
- **Phase 4:** Hold-update policy + 5 baselines + analyst-capacity queue + adversarial & 2027–2028 stress tests.
- **Phase 5:** Official RBI 27 Nov 2026 PDF verification + compliant-mode case workflow state machine.
- **Phase 6:** FastAPI backend + Streamlit investigator dashboard (money trail, hold history, reason codes).
- **Phase 7:** Final evaluation report (with failures!), demo video script, technical article, honest resume bullets & mock interview questions.
