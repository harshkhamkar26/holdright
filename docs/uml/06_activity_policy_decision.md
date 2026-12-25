# 06 — Activity Diagram: Disagreement-Band Hold-Update Policy

```mermaid
flowchart TD
    S([Start: New Visible Event]) --> E{Event Type?}

    E -->|Customer Proof Cleared| REL[RELEASE hold -> 0\nReason: CUSTOMER_CLEARED]
    E -->|LEA Legal Directive| LEG[Lock to Legal Amount\nReason: LEA_DIRECTIVE]
    E -->|30d LEA Timeout Day 31| AUTO[AUTO_RELEASE_EDD\nReason: LEA_TIMEOUT_30D]
    E -->|Transfer / Complaint / Flag| TR[Run FIFO, LIFO, Proportional]

    TR --> BAND["Compute:\nfloor L = min(FIFO, LIFO, Prop)\nceiling U = max(FIFO, LIFO, Prop)\nband D = U - L"]
    BAND --> RISK["Score calibrated p(a, t)\n+ account friction cost c_fp"]
    RISK --> CALC["g = cost_weight(p, c_fp, c_fn) in [0, 1]\ntarget = clip(L + g * D, 0, balance)"]
    CALC --> HYST{"|target - current_hold|\n>= delta_min?"}

    HYST -->|No| MNT[MAINTAIN\nReason: WITHIN_HYSTERESIS]
    HYST -->|Yes| DIR{Compare target vs current}

    DIR -->|current == 0 and target > 0| INIT[INIT_HOLD = target\nRequire approver if needed]
    DIR -->|target > current| INC[INCREASE hold -> target\nReason: NEW_TAINT_OR_RISK]
    DIR -->|0 < target < current| DEC[REDUCE hold -> target\nReason: DISSIPATION_OR_LOWER_RISK]
    DIR -->|target == 0| REL0[RELEASE hold -> 0\nReason: ZERO_TAINT_BOUND]

    INIT --> ESC{High uncertainty D\nor High value?}
    INC --> ESC
    ESC -->|Yes| Q[ESCALATE to Analyst Queue]
    ESC -->|No| LOG[Append AuditLog Record]

    REL --> LOG
    LEG --> LOG
    AUTO --> LOG
    MNT --> LOG
    DEC --> LOG
    REL0 --> LOG
    Q --> LOG
    LOG --> END([End])
```
