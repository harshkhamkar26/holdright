# 05 — State Machine: Debit Hold & Case Lifecycle

> [!NOTE]
> Mapped to public `rbi.org.in` excerpts of `RBI/2026-27/311` (27 Nov 2026, effective 1 Jul 2027), including `5-year` retention (para `50(1A)`), `30d` Nodal Officer grievance SLA, and configurable `lea_timer_anchor` (`police_reference` vs `hold_date`). **Does not claim RBI compliance.** See [`../03_rbi_mapping.md`](../03_rbi_mapping.md).

```mermaid
stateDiagram-v2
    [*] --> ALERTED : Suspicion / Complaint arrives

    ALERTED --> DISMISSED : Below objective threshold
    ALERTED --> PENDING_APPROVAL : High suspicion + objective trigger
    PENDING_APPROVAL --> DISMISSED : Senior approver rejects
    PENDING_APPROVAL --> ACTIVE_HOLD : Approved (notice sent, t0)

    state ACTIVE_HOLD {
        [*] --> SIZED_PARTIAL
        SIZED_PARTIAL --> SIZED_PARTIAL : New event -> INCREASE / REDUCE / MAINTAIN
    }

    ACTIVE_HOLD --> CUSTOMER_REVIEW : Explanation & docs received (<= 7d)
    ACTIVE_HOLD --> ESCALATED_LEA : No reply within 7d window

    CUSTOMER_REVIEW --> RELEASED : Bank satisfied (within 7d review)
    CUSTOMER_REVIEW --> ESCALATED_LEA : Bank unsatisfied (within 7d review)

    ESCALATED_LEA --> LEGAL_FREEZE : Valid LEA / court directive (<= 30d)
    ESCALATED_LEA --> AUTO_RELEASE_EDD : No LEA directive after 30d (day 31)

    AUTO_RELEASE_EDD --> RELEASED : Enhanced due diligence completed
    LEGAL_FREEZE --> CLOSED_RESTORED : Lawful resolution / restoration
    RELEASED --> [*]
    DISMISSED --> [*]
    CLOSED_RESTORED --> [*]
```
