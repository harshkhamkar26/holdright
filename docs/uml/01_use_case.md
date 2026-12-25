# 01 — Use Case Diagram (HoldRight)

> Note: Mermaid does not have a dedicated UML use-case keyword, so actors and system-boundary use cases are modeled with `flowchart LR`.

```mermaid
flowchart LR
    Analyst(["Fraud Analyst"])
    Approver(["Senior Approver"])
    Customer(["Account Holder (Sim)"])
    LEA(["Law Enforcement (Sim)"])
    Researcher(["Researcher / Evaluator"])

    subgraph HR["HoldRight System Boundary"]
        UC1(("Replay Events Chronologically"))
        UC2(("Compute FIFO / LIFO / Prop Taint"))
        UC3(("Score Account Risk"))
        UC4(("Resize / Hold / Release Funds"))
        UC5(("Review Escalated Case"))
        UC6(("Approve High-Suspicion Hold"))
        UC7(("Submit Explanation & Proof"))
        UC8(("Issue Legal Hold Directive"))
        UC9(("Inspect Trail & Audit Log"))
        UC10(("Benchmark vs 5 Baselines"))
        UC11(("Run Adversarial Stress Tests"))
    end

    Analyst --> UC5
    Analyst --> UC9
    Approver --> UC6
    Approver --> UC9
    Customer --> UC7
    LEA --> UC8
    Researcher --> UC1
    Researcher --> UC10
    Researcher --> UC11

    UC5 -.->|"includes"| UC9
    UC6 -.->|"triggers"| UC4
    UC7 -.->|"feeds evidence"| UC4
    UC8 -.->|"overrides timer"| UC4
    UC10 -.->|"uses"| UC1
    UC10 -.->|"uses"| UC2
    UC10 -.->|"uses"| UC3
    UC10 -.->|"uses"| UC4
```
