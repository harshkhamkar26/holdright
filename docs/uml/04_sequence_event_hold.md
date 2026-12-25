# 04 — Sequence Diagram: Event-to-Hold Update (HoldRight)

```mermaid
sequenceDiagram
    autonumber
    participant R as ReplayEngine
    participant F as FeatureStore (t<=now)
    participant M as RiskScorer
    participant T as TracingEngine (FIFO/LIFO/Prop)
    participant P as HoldRightPolicy
    participant Q as AnalystQueue
    participant W as CaseWorkflow
    participant A as AuditLog (append-only)

    R->>R: Pop next event by (visible_time, event_id)
    Note over R: Future events (t > now) are inaccessible

    par Update time-safe state
        R->>T: apply_event(event)
        T-->>T: Verify exact minor-unit conservation
        T-->>P: TraceSnapshot (floor, ceiling, band)
    and Score affected accounts
        R->>F: update_graph_and_velocity(event)
        F->>M: features(account_id, as_of=now)
        M-->>P: RiskScore (calibrated p, reason codes)
    end

    P->>P: Compute target_hold = clip(L + g(p, c_fp, c_fn) * D)
    P->>P: Apply dead-band hysteresis (|delta| >= delta_min)

    alt Action == HOLD_INIT / INCREASE / REDUCE / RELEASE
        P->>W: propose(HoldDecision)
        W->>A: append(HoldDecision + reason + prev_hash)
    else Action == ESCALATE
        P->>Q: enqueue(case_id, priority, expiry_time)
        Q-->>W: Analyst decision (or expired alert)
        W->>A: append(Escalation / Review / Expiry record)
    else Action == MAINTAIN
        P->>A: log_no_op(optional trace ref)
    end
```
