# Project 02: Financial Fraud Intelligence System

**Domain:** FinTech / ML / Graph Analytics  
**Status:** Proposal — not yet implemented  
**Primary objective:** Build a reproducible, evaluated and demonstrable prototype.

## 1. Problem statement
Financial fraud patterns evolve and may involve unusual transaction behaviour or coordinated relationships among accounts, devices and merchants. A classifier alone may miss novel patterns and can overwhelm investigators with false positives.

## 2. Proposed solution
Create a research prototype that ranks suspicious transactions for human investigation, combines supervised classification with anomaly signals and graph-based relationship features, and explains the evidence behind each alert.

## 3. Intended users
Define and validate the primary user during discovery. Likely users include analysts, operations teams, engineers or decision-makers in the selected domain. Do not assume a user requirement without evidence.

## 4. Scope: what we are doing
1. Choose a public, appropriately licensed transaction dataset and document its limitations.
2. Build data validation, leakage checks and temporal splitting.
3. Establish simple rules and logistic regression baselines.
4. Train tree-based models and calibrate risk scores.
5. Address class imbalance using appropriate training-only methods and threshold analysis.
6. Engineer behavioural and graph relationship features where dataset fields permit.
7. Create investigator dashboard with reason codes and case notes.
8. Simulate review-capacity constraints and measure operational utility.

## 5. Non-goals: what we are NOT doing
- Blocking or freezing real accounts.
- Using synthetic relationships as proof of real criminal networks.
- Reporting accuracy as the primary metric on highly imbalanced data.
- Claiming live fraud prevention without a real-time integration.
- Using private banking/customer data without authorization.

## 6. Suggested technology
- Python, SQL, Pandas/Polars, Scikit-learn, XGBoost or LightGBM.
- NetworkX for initial graph features; graph neural networks only if justified.
- FastAPI, PostgreSQL, Plotly/React.
- Optional Kafka only for a demonstrated streaming prototype.

## 7. Evaluation plan
- PR-AUC and ROC-AUC, with class prevalence reported.
- Recall at fixed precision or precision at fixed review capacity.
- False-positive rate and alert volume.
- Calibration, detection delay and temporal generalization.
- Ablation: rules vs ML vs graph features.

## 8. Data strategy
- Prefer public datasets with clear provenance and permitted use.
- Record source URL, access date, license/terms, fields, units, collection method and known limitations.
- Create a data dictionary and validation checks before modelling.
- Split data according to the problem: temporal split for time-dependent problems; grouped split where entities repeat; stratified split where appropriate.
- Keep a small, untouched final test set.
- Do not invent data or claim that a dataset represents an entire industry.

## 9. Initial logical architecture
```text
Data sources -> Ingestion and validation -> Storage / feature preparation
                                         -> Baseline and advanced methods
                                         -> Evaluation and error analysis
                                         -> API / application -> Dashboard / user
                                         -> Logs, tests and monitoring
```
Adapt this architecture to the actual project. Do not add infrastructure that does not solve a requirement.

## 10. Risks and responsible use
- Public dataset may be anonymized, simulated or old; state this clearly.
- No real financial identifiers or personal data in repository.
- Model output is decision support, not a final accusation.
- Assess disparate impact and explainability limitations.

## 11. Deliverables
- Problem statement and scope.
- Data card and data dictionary.
- Reproducible notebooks/scripts.
- Baseline and advanced model comparison (where ML is appropriate).
- Evaluation report with error analysis.
- Working application/API demonstration.
- Tests, setup instructions and architecture diagram.
- Limitations and future-work section.
- Short demo video and portfolio summary.

## 12. Suggested target roles
Data Scientist, Risk Analyst, Fraud Analytics, ML Engineer

## 13. Completion criteria
The project is complete only when the evaluation can be reproduced, the main workflow runs, limitations are documented, and every portfolio claim is supported by repository evidence.

## 14. Current status
- Implemented: Nothing yet; this is a planning document.
- In progress: Problem discovery and scope selection.
- Planned: The phases listed above.
- Blocked/unknown: Dataset choice, final user requirements, hosting choice and exact implementation design.
