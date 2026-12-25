# Data Provenance, Licences & Local Setup — HoldRight

Raw datasets live in `data/raw/` and are **gitignored** (never committed to GitHub).
All integrity hashes are recorded in [`checksums.sha256`](checksums.sha256).

> [!IMPORTANT]
> **All datasets here are synthetic.** None of them are real Indian UPI transactions, and **no personal/PII data** is used anywhere in HoldRight.

---

## 1. Datasets Stored Locally (`data/raw/`)

### A. IBM Transactions for Anti-Money Laundering — `HI-Small`
- **Folder:** `data/raw/ibm_aml_hi_small/`
- **Files:**
  - `HI-Small_Trans.csv.zip` (91,084,571 bytes; expands to `HI-Small_Trans.csv`, 475,664,283 bytes)
  - `HI-Small_accounts.csv` (34,053,187 bytes)
  - `HI-Small_Patterns.txt` (323,844 bytes)
  - `LICENSE_CDLA-Sharing-1.0.txt` (11,233 bytes)
- **Original Official Source:** [IBM/AML-Data](https://github.com/IBM/AML-Data) (Erik Altman et al.) · Kaggle: `ealtman2019/ibm-transactions-for-anti-money-laundering-aml`
- **Direct Mirrors Used (2026-12-25):**
  - `HI-Small_accounts.csv` & `HI-Small_Patterns.txt`: `https://huggingface.co/datasets/OsamaMIT/IBM-AML-HI-Small`
  - `HI-Small_Trans.csv.zip`: `https://huggingface.co/datasets/eexzzm/IBM-Transactions-for-Anti-Money-Laundering-HI-Small-Trans`
- **Licence:** **CDLA-Sharing-1.0** (Community Data License Agreement – Sharing – Version 1.0). *(Wrapper code repo is Apache-2.0; data is CDLA-Sharing-1.0.)*
- **Access Date:** 2026-12-25
- **Verified Schema Quirks (Must Handle in Phase 1):**
  1. **Duplicate column header `Account`:** `HI-Small_Trans.csv` header is literally:
     `Timestamp,From Bank,Account,To Bank,Account,Amount Received,Receiving Currency,Amount Paid,Payment Currency,Payment Format,Is Laundering`
     Rename positionally to `from_account` and `to_account` during ingestion!
  2. **Unsorted timestamps:** Rows are NOT sorted chronologically (e.g., row 1 is `2022/09/01 00:20`, row 3 is `2022/09/01 00:00`). Replay engine **must** sort stably by `(timestamp, row_id)`.
  3. **Minute-level resolution:** Format is `YYYY/MM/DD HH:MM`. Multiple transfers within the same minute require deterministic tie-breaking.
  4. **Self-loops & multi-currency rows:** Contains `Reinvestment` self-transfers and FX pairs (`Payment Currency` vs. `Receiving Currency`). Tracing conservation checks must normalize currency explicitly or partition per currency.
  5. **No bank balance / complaint arrival / customer reply fields:** IBM AML models multi-day virtual-world bank laundering, NOT Indian UPI instant holds.
- **Verified Full-File Profile (`scripts/profile_phase1.py`, 2026-12-25):**
  - Total rows: **5,078,345** (`2022-09-01 00:00 UTC` → `2022-09-18 16:18 UTC`)
  - Laundering positives: **5,177 (0.1019%)** — severe imbalance (~1 in 981)
  - Self-loops: **591,212 (11.64%)** *(concentrated heavily in early timestamps — 73.6% in first 200k rows!)*
  - FX mismatches (`Payment Currency != Receiving Currency`): **72,170 (1.42%)**
  - Out-of-order rows (`ts < prev_ts`): **2,418,736 (47.6%)**
  - Top currencies: USD (`1,895,172`), EUR (`1,168,297`), CHF (`234,860`), Yuan (`213,752`), Shekel (`192,184`), Rupee (`190,202`)

### B. IBM AMLSim Official Sample — `20K_cycle200`
- **Folder:** `data/raw/ibm_amlsim_sample/`
- **Files:**
  - `20K_cycle200.tgz` (1,280,049 bytes — contains `nodes.csv`, `transactions.csv`, `metadata.txt`, plots)
  - `LICENSE_Apache-2.0.txt` (11,357 bytes)
- **Official Source:** [IBM/AMLSim](https://github.com/IBM/AMLSim) (`sample/20K_cycle200.tgz`)
- **Licence:** **Apache-2.0**
- **Access Date:** 2026-12-25
- **Verified Profile:** `20,000 nodes` (`945 fraud nodes`, 4.73%), `117,805 transactions`, `14 self-loops`, `0 out-of-order`.
- **Purpose:** Lightweight fixture for fast unit tests, smoke tests, and cycle-typology conservation verification.

### C. HoldRight Synthetic Scam & Adversarial Scenarios *(Phase 1)*
- Generated locally by `src/holdright/ingestion/scenarios.py` (to be built in Phase 1).
- Strictly separated from IBM AML in all evaluation tables.

---

## 2. Re-downloading on a Fresh Machine

```powershell
# From repo root (PowerShell)
New-Item -ItemType Directory -Force -Path data\raw\ibm_aml_hi_small, data\raw\ibm_amlsim_sample | Out-Null

curl.exe -L --fail -o data\raw\ibm_aml_hi_small\HI-Small_Patterns.txt `
  "https://huggingface.co/datasets/OsamaMIT/IBM-AML-HI-Small/resolve/main/HI-Small_Patterns.txt"
curl.exe -L --fail -o data\raw\ibm_aml_hi_small\HI-Small_accounts.csv `
  "https://huggingface.co/datasets/OsamaMIT/IBM-AML-HI-Small/resolve/main/HI-Small_accounts.csv"
curl.exe -L --fail -o data\raw\ibm_aml_hi_small\HI-Small_Trans.csv.zip `
  "https://huggingface.co/datasets/eexzzm/IBM-Transactions-for-Anti-Money-Laundering-HI-Small-Trans/resolve/main/HI-Small_Trans.csv.zip"
curl.exe -L --fail -o data\raw\ibm_aml_hi_small\LICENSE_CDLA-Sharing-1.0.txt `
  "https://raw.githubusercontent.com/spdx/license-list-data/main/text/CDLA-Sharing-1.0.txt"

curl.exe -L --fail -o data\raw\ibm_amlsim_sample\20K_cycle200.tgz `
  "https://raw.githubusercontent.com/IBM/AMLSim/master/sample/20K_cycle200.tgz"
curl.exe -L --fail -o data\raw\ibm_amlsim_sample\LICENSE_Apache-2.0.txt `
  "https://raw.githubusercontent.com/IBM/AMLSim/master/LICENSE"
```

Verify SHA-256 digests against [`checksums.sha256`](checksums.sha256).

---

## 3. Optional Future Datasets (Not Downloaded Yet)
- **PaySim** (`ealaxi/paysim1` on Kaggle; simulator at `EdgarLopezPhD/PaySim` under GPL-3.0, dataset CC BY 4.0) — mobile-money P2P velocity benchmark (requires Kaggle auth).
- **SAML-D** (`berkanoztas/synthetic-transaction-monitoring-dataset-aml` on Kaggle; CC BY-NC-SA 4.0, non-commercial only).
