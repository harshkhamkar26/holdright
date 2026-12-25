# RBI 27 November 2026 SOP Mapping Matrix — HoldRight

> [!WARNING]
> **NOT verified against the official RBI PDF text yet.**  
> Every row below is a **preliminary placeholder** based on public search summaries of `RBI/2026-27/311` (`DoR.AML.REC.No.263/14-01-001/2026-27`, issued **27 November 2026**, effective **1 July 2027**).  
> Before Phase 5 implementation begins, **every single row MUST be verified clause-by-clause against the official PDF downloaded from `rbi.org.in`**. HoldRight **does not claim RBI compliance**.

---

## Circular Metadata (to verify on official PDF)
- **Title:** Reserve Bank of India (Commercial Banks – Know Your Customer) Second Amendment Directions, 2026 *(plus parallel directions for SFBs, Payments Banks, LABs, RRBs, UCBs)*
- **Reference:** `RBI/2026-27/311` · `DoR.AML.REC.No.263/14-01-001/2026-27`
- **Issue Date:** 27 November 2026
- **Effective Date:** 1 July 2027 (banks may adopt earlier)
- **Official Source:** `https://www.rbi.org.in` → Notifications / Press Releases *(save exact PDF link & clause numbers here in Phase 5)*

---

## Clause-to-System Mapping Table

| ID | Topic (Preliminary Summary) | Draft HoldRight Mapping | Official Clause Ref | Status |
|---|---|---|---|---|
| `RBI-01` | High degree of suspicion + objective parameters before placing debit hold (no mechanical blanket freeze) | `HoldPolicy` requires calibrated score/evidence trigger + logged reason; never blanket-freezes by default | TBD | `NEEDS_OFFICIAL_PDF_VERIFICATION` |
| `RBI-02` | Approval by appropriately senior officer before placing debit hold | `CaseWorkflow` records `approver_role` (maker-checker separation) | TBD | `NEEDS_OFFICIAL_PDF_VERIFICATION` |
| `RBI-03` | Scope: debit hold on specific disputed amount vs. whole account | Partial hold sizing in minor units capped at traced/disputed balance | TBD | `NEEDS_OFFICIAL_PDF_VERIFICATION` |
| `RBI-04` | Prompt digital notification to account holder after placing hold | `NOTICE_SENT` event + timestamp `notice_sent_at` | TBD | `NEEDS_OFFICIAL_PDF_VERIFICATION` |
| `RBI-05` | Customer explanation & document submission window (**7 calendar days** from notice/hold — verify exact trigger!) | Timer `customer_reply_due_at = notice_or_hold_ts + 7d` | TBD | `NEEDS_OFFICIAL_PDF_VERIFICATION` |
| `RBI-06` | Bank review period after receiving customer reply (**7 calendar days** — verify exact wording!) | Timer `bank_review_due_at = reply_ts + 7d`; lift if satisfied | TBD | `NEEDS_OFFICIAL_PDF_VERIFICATION` |
| `RBI-07` | Escalation to Jurisdictional Police Authority / Cyber Cell if unsatisfied or no reply | State transition → `ESCALATED_LEA` with `lea_escalated_at` | TBD | `NEEDS_OFFICIAL_PDF_VERIFICATION` |
| `RBI-08` | Hold expiry / release if no valid legal directive within **30 days** of police report (lift on **31st day**, subject to EDD) | Timer `lea_expiry_due_at = lea_escalated_at + 30d`; auto-transition to `AUTO_RELEASE_PENDING_EDD` / `RELEASED` | TBD | `NEEDS_OFFICIAL_PDF_VERIFICATION` |
| `RBI-09` | Customer grievance redressal timeline (summary mentions 30 calendar days — verify!) | Track simulated grievance ticket & SLA metric | TBD | `NEEDS_OFFICIAL_PDF_VERIFICATION` |
| `RBI-10` | Record retention (**5 years** for holds, releases, communications — verify!) | Append-only audit log schema with retention tag `retain_until` | TBD | `NEEDS_OFFICIAL_PDF_VERIFICATION` |

---

## Phase 5 Gate
Phase 5 **cannot start** until:
1. Official PDF is inspected from `rbi.org.in` (no third-party blog summaries).
2. Every `TBD` clause reference is populated verbatim with exact day-count triggers (calendar vs. working days, notice date vs. hold date).
3. Any difference between `RBI/2026-27/311` and our simulated prototype is flagged explicitly in this file.
