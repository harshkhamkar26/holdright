# RBI 27 November 2026 SOP Mapping Matrix — HoldRight

> [!IMPORTANT]
> **HoldRight does NOT claim RBI compliance.**  
> Rows below reflect **public `rbi.org.in` excerpts** of `RBI/2026-27/311` (`DoR.AML.REC.No.263/14-01-001/2026-27`, issued **27 November 2026**, effective **1 July 2027**). Before any production/legal use, check the full paginated PDF directly on `rbi.org.in` — two items below explicitly flag minor excerpt-wording ambiguity so we keep them **configurable** rather than guessing!

---

## Circular Metadata
- **Title:** Reserve Bank of India (Commercial Banks – Know Your Customer) Second Amendment Directions, 2026 *(with parallel amendments for SFBs, Payments Banks, LABs, RRBs, UCBs)*
- **Reference:** `RBI/2026-27/311` · `DoR.AML.REC.No.263/14-01-001/2026-27`
- **Issue Date:** 27 November 2026
- **Effective Date:** 1 July 2027 *(banks may implement earlier)*
- **Source:** Official RBI website `https://www.rbi.org.in` (Notifications / Press Releases)

---

## Clause-to-System Mapping Table (`src/holdright/workflow/state_machine.py`)

| ID | Requirement (Verified via `rbi.org.in` Excerpts) | HoldRight Implementation | Verification Status |
|---|---|---|---|
| `RBI-01` | High degree of suspicion + objective parameters; avoid mechanical blanket account freezes | `HoldRightPolicy` computes partial amount + structured reason codes; `CaseWorkflowEngine` requires alert before hold | `EXCERPT_VERIFIED` |
| `RBI-02` | Approval at appropriately higher internal level before bank-initiated debit hold | `approve_and_place_hold()` enforces **maker-checker** (`approver_id != maker_id`) AND `SENIOR_OFFICER` / `NODAL_OFFICER` role | `EXCERPT_VERIFIED` |
| `RBI-03` | Debit hold on specific disputed amount or account | `hold_amount_minor` exact partial integer minor units | `EXCERPT_VERIFIED` |
| `RBI-04` | Prompt digital notification (next working day max noted in excerpts) | `notice_sent_at` recorded; must be `>= hold_placed_at` | `EXCERPT_VERIFIED` *(exact holiday calendar out of scope)* |
| `RBI-05` | **7 calendar days** for customer explanation + supporting docs | `customer_reply_due_at = notice_sent_at + 7d` | `EXCERPT_VERIFIED` *(anchor flag configurable if PDF specifies hold date)* |
| `RBI-06` | **7 calendar days** for bank review after receipt of explanation | `bank_review_due_at = reply_ts + 7d`; `satisfied=True` → `RELEASED`, else `ESCALATED_LEA` | `EXCERPT_VERIFIED` |
| `RBI-07` | Refer/report to Jurisdictional Police Authority if unsatisfied or no reply | `advance_timers()` transitions `ACTIVE_HOLD` → `ESCALATED_LEA` past day 7 | `EXCERPT_VERIFIED` |
| `RBI-08` | **30 calendar days** wait; if no statutory directive, lift hold on **31st day** subject to EDD | `ESCALATED_LEA` → `AUTO_RELEASE_EDD` past `30d` → `complete_edd_release()` → `RELEASED`. **Excerpts vary between `police_reference` vs `hold_date` anchor → made configurable via `CaseWorkflowConfig.lea_timer_anchor`!** | `EXCERPT_VERIFIED_WITH_ANCHOR_FLAG` |
| `RBI-09` | Nodal Officer grievance redressal acknowledged & resolved within **30 calendar days** | `GrievanceTicket` assigned `NODAL_OFFICER`, `due_at = opened_at + 30d`, `is_overdue()` check | `EXCERPT_VERIFIED` |
| `RBI-10` | **5-year record maintenance** (**inserted para `50(1A)`**): dates, reasons, correspondence, police interactions | `retain_until = hold_placed_at + 5 years`; SHA-256 hash-chained `AuditLog` logs every transition | `EXCERPT_VERIFIED (para 50(1A))` |

---

## Remaining Manual Legal Check
Before any real-world/institutional deployment (outside this synthetic student research prototype), legal counsel must verify:
1. Full paginated PDF wording of `RBI/2026-27/311` on **day-30 anchor** (`police_reference` vs `hold_date`) and **day-7 anchor** (`notice_date` vs `hold_date`).
2. Whether any category-specific parallel direction (UCB / RRB / Payments Bank) differs from Commercial Banks.
