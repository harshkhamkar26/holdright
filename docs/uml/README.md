# UML Diagrams — HoldRight

All UML diagrams are authored in **Mermaid** so they are version-controlled, diffable in pull requests, and render natively on GitHub (see ADR-002 in [`../02_sdd.md`](../02_sdd.md)).

| # | Diagram | UML Type | What It Shows |
|---|---|---|---|
| 1 | [01_use_case.md](01_use_case.md) | Use Case | Actors (Analyst, Senior Approver, Customer, LEA, Researcher) & core system interactions |
| 2 | [02_component_architecture.md](02_component_architecture.md) | Component / Architecture | End-to-end modules from ingestion & replay to FastAPI & Streamlit |
| 3 | [03_class_domain_model.md](03_class_domain_model.md) | Class / Domain Model | Core immutable entities, policies, tracing engines & audit log |
| 4 | [04_sequence_event_hold.md](04_sequence_event_hold.md) | Sequence | Chronological event → trace ×3 → risk score → policy update → append-only audit |
| 5 | [05_state_hold_lifecycle.md](05_state_hold_lifecycle.md) | State Machine | Debit-hold & case lifecycle with RBI-like windows (pending official PDF verification) |
| 6 | [06_activity_policy_decision.md](06_activity_policy_decision.md) | Activity | Consensus-floor + disagreement-band decision flow with dead-band hysteresis |

**Maintenance Rule:** Any commit that changes module boundaries, domain fields, policy logic, or workflow states **must update the matching UML diagram in the same commit or PR**.
