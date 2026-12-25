# 03 — Class / Domain Model Diagram (HoldRight)

```mermaid
classDiagram
    class Account {
        +str account_id
        +str bank_id
        +str currency
        +int initial_balance_minor
        +AccountArchetype archetype
        +datetime created_at
        +DatasetSource source
    }

    class TransactionEvent {
        +str tx_id
        +datetime event_time
        +datetime visible_time
        +str from_account_id
        +str to_account_id
        +int amount_paid_minor
        +str payment_currency
        +int amount_received_minor
        +str receiving_currency
        +str channel
        +bool is_self_loop
        +bool is_fx_mismatch
    }

    class EvidenceEvent {
        +str event_id
        +EventType event_type
        +datetime event_time
        +datetime visible_time
        +str case_id
        +str account_id
        +str seed_tx_id
        +int amount_minor
    }

    class LabelRecord {
        <<held out from replay>>
        +str entity_id
        +bool is_illicit
        +str label_kind
        +str pattern_tag
    }

    class ReplayEvent {
        +datetime visible_time
        +int sort_priority
        +str event_id
        +EventType event_type
        +payload
    }

    class EventTimeReplayEngine {
        -tuple~ReplayEvent~ _sorted_events
        -int _reordered_count
        +stats ReplayStats
        +stream(until_time)
        +run(consumer, until_time) ReplayStats
    }

    class ReplayContext {
        +datetime as_of_time
        +int seq_index
        +int tx_seen
        +int evidence_seen
        +has_seen(event_id) bool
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

    class MultiRuleTracer {
        -list~TransactionEvent~ _history
        -bool _active
        +observe_transaction(tx)
        +activate_case(seed_tx_id)
        +snapshot_account(account_id, event_id, as_of_time) TraceSnapshot
        +conservation_reports() dict~str, ConservationReport~
    }

    class ConservationReport {
        +str rule_name
        +int seed_amount_minor
        +int in_tracked_accounts_minor
        +int dissipated_offramps_minor
        +bool is_exact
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

    ReplayEvent o-- TransactionEvent : wraps
    ReplayEvent o-- EvidenceEvent : wraps
    EventTimeReplayEngine o-- ReplayEvent : emits chronologically
    EventTimeReplayEngine --> ReplayContext : passes read-only view
    TracingRule <|.. FIFOTracer
    TracingRule <|.. LIFOTracer
    TracingRule <|.. ProportionalTracer
    FIFOTracer o-- TaintLot
    LIFOTracer o-- TaintLot
    ProportionalTracer ..> Account : reads balance
    MultiRuleTracer o-- FIFOTracer
    MultiRuleTracer o-- LIFOTracer
    MultiRuleTracer o-- ProportionalTracer
    MultiRuleTracer --> ConservationReport : verifies
    TracingRule --> TraceSnapshot : produces
    BaseHoldPolicy <|.. HoldRightPolicy
    BaseHoldPolicy <|.. BaselineStaticPolicy
    BaseHoldPolicy ..> TraceSnapshot : uses
    BaseHoldPolicy ..> RiskScore : uses
    BaseHoldPolicy --> HoldDecision : emits
    Case "1" o-- "*" HoldDecision : audit trail
    Case "1" o-- "*" TraceSnapshot : history
```
