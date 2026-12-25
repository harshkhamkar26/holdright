# 03 — Class / Domain Model Diagram (HoldRight)

```mermaid
classDiagram
    class Account {
        +str account_id
        +str bank_id
        +int balance_minor
        +str archetype
        +datetime created_at
    }

    class TransactionEvent {
        +str tx_id
        +datetime event_time
        +datetime visible_time
        +str from_acct
        +str to_acct
        +int amount_minor
        +str currency
        +str channel
    }

    class TaintLot {
        +str lot_id
        +str case_id
        +str account_id
        +int amount_minor
        +int tainted_minor
        +datetime arrived_at
    }

    class TracingRule {
        <<interface>>
        +str rule_name
        +apply_transfer(tx)
        +tainted_balance(account_id) int
        +check_conservation() bool
    }

    class FIFOTracer
    class LIFOTracer
    class ProportionalTracer

    class TraceSnapshot {
        +str snapshot_id
        +str case_id
        +str event_id
        +str account_id
        +int fifo_minor
        +int lifo_minor
        +int prop_minor
        +int floor_minor
        +int ceiling_minor
        +int band_minor
    }

    class RiskScore {
        +str account_id
        +datetime as_of_time
        +str model_version
        +float calibrated_prob
        +list~str~ reason_codes
    }

    class BaseHoldPolicy {
        <<interface>>
        +str policy_name
        +decide(snapshot, risk, current_hold, balance) HoldDecision
    }

    class HoldRightPolicy
    class BaselineStaticPolicy

    class HoldDecision {
        +str decision_id
        +str case_id
        +str account_id
        +str event_id
        +datetime decided_at
        +str action
        +int prev_hold_minor
        +int new_hold_minor
        +str reason_code
        +str reason_detail
        +str prev_hash
        +str entry_hash
    }

    class Case {
        +str case_id
        +str status
        +str seed_tx_id
        +datetime reported_at
        +datetime notice_sent_at
        +datetime customer_reply_due_at
        +datetime bank_review_due_at
        +datetime lea_escalated_at
        +datetime lea_expiry_due_at
        +str approver_role
    }

    TracingRule <|.. FIFOTracer
    TracingRule <|.. LIFOTracer
    TracingRule <|.. ProportionalTracer
    FIFOTracer o-- TaintLot
    LIFOTracer o-- TaintLot
    ProportionalTracer ..> Account : reads balance
    TracingRule --> TraceSnapshot : produces
    BaseHoldPolicy <|.. HoldRightPolicy
    BaseHoldPolicy <|.. BaselineStaticPolicy
    BaseHoldPolicy ..> TraceSnapshot : uses
    BaseHoldPolicy ..> RiskScore : uses
    BaseHoldPolicy --> HoldDecision : emits
    Case "1" o-- "*" HoldDecision : audit trail
    Case "1" o-- "*" TraceSnapshot : history
```
