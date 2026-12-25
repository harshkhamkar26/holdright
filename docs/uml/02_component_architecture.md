# 02 — Component & Architecture Diagram (HoldRight)

```mermaid
flowchart TB
    subgraph DATA["Data Sources (Synthetic Only)"]
        IBM["IBM AML HI-Small\n(CDLA-Sharing-1.0)"]
        SIM["IBM AMLSim 20K\n(Apache-2.0 fixture)"]
        SCAM["HoldRight Scam & 2027-28\nAdversarial Generator"]
    end

    subgraph CORE["HoldRight Core Engine (src/holdright)"]
        ING["ingestion/\nSchema Adapters & Validation"]
        REP["replay/\nEvent-Time Engine + Arrival Lag"]
        TR["tracing/\nFIFO · LIFO · Proportional\n(exact minor units)"]
        FEAT["features/\nCausalFeatureExtractor\n(9 tabular + 11 graph)"]
        SC["scoring/\nrules-v1 · LogReg · LightGBM\n+ Platt Calibration"]
        POL["policy/\nHoldRight + 5 Baselines\n+ Analyst Capacity Queue"]
        WF["workflow/\nCase & Hold State Machine\n(RBI Timeline Stub -> Phase 5)"]
        AUD["audit/\nAppend-Only Decision Log"]
        EVAL["eval/\nPareto Metrics & Stress Suite"]
    end

    subgraph APP["Presentation Layer (Phase 6)"]
        API["api/\nFastAPI REST Service"]
        UI["dashboard/\nStreamlit Investigator UI"]
    end

    IBM --> ING
    SIM --> ING
    SCAM --> ING
    ING --> REP

    REP -->|"Event (t <= now)"| TR
    REP -->|"Event (t <= now)"| FEAT
    FEAT --> SC
    TR -->|"floor, ceiling, band"| POL
    SC -->|"calibrated p(a,t)"| POL
    POL -->|"action + reason"| WF
    WF --> AUD
    POL --> EVAL
    AUD --> API
    WF --> API
    TR --> API
    EVAL --> API
    API --> UI
```
