# Fact and Decision Matrix — The Missing Context
**Organization**: Acme Engineering Corp (`org-acme`)  
**Scope**: Fictional Projects Phoenix, Atlas, and Cedar  

This matrix defines the ground-truth facts, bitemporal coordinates, authority details, and expected system behavior.

---

## 1. Truth Coordinates & Authority Precedence

$$\text{Truth} = \text{Valid Time} \land \text{Authorized Sign-Off} \land \text{Supported Evidence} \land \neg \text{Superseded}$$

The system evaluates:
1. **Decision Authority**: Did an authorized leader explicitly sign off? (Unsigned proposals or chat recommendations are NEVER marked `APPROVED`).
2. **Temporal Validity**: Valid time (when the fact was true in the real organization) takes precedence over transaction time (when the file was uploaded).
3. **Evidence Integrity**: Facts must be backed by exact quotes and offsets.
4. **Uncertainty & Abstention**: Genuine contradictions or missing evidence produce explicit uncertainty responses instead of guessed answers.

---

## 2. Canonical Decision & Fact Matrix

| Canonical Fact / Decision ID | Project | Stated Decision / Fact | Lifecycle Status | Authority Status & Approver | Valid Time (Effective) | Recorded Time (System Known) | Supporting Source IDs & Quotes | Expected System Output |
|---|---|---|---|---|---|---|---|---|
| `DEC-PHX-RELEASE-ORIG` | `PRJ-PHX` | Proposed launch date: Friday, Oct 10, 2026 | `PROPOSED` | `APPROVER_AUTHORITY_UNVERIFIED` (None) | 2026-09-01 | 2026-09-01 | `SRC-PHX-001`: "Engineering proposed launching phase 1 on Friday, October 10, 2026." | "Friday, Oct 10 was an early proposal, not an approved decision." |
| `DEC-PHX-RELEASE-FINAL` | `PRJ-PHX` | **Approved launch date: Tuesday, Nov 17, 2026** | `APPROVED` | `AUTHORIZED_APPROVER` (Elena Rostova, VP CX) | 2026-09-28 | 2026-09-28 | `SRC-PHX-003`: "The Executive Review Board formally approved shifting the Project Phoenix general release date to Tuesday, November 17, 2026." | **"Current authoritative release date is Tuesday, November 17, 2026, approved by Elena Rostova."** |
| `PROP-PHX-RELEASE-WED` | `PRJ-PHX` | Informal suggestion: Wednesday, Nov 18, 2026 | `PROPOSED` | `APPROVER_AUTHORITY_UNVERIFIED` (Dave Junior) | 2026-10-14 | 2026-10-14 | `SRC-PHX-005`: "Wednesday Nov 18 is unapproved. Any change... requires formal VP review." | "Wednesday, Nov 18 is an unapproved suggestion from chat; Tuesday Nov 17 remains authoritative." |
| `SEC-PHX-CVE-2026-9099` | `PRJ-PHX` | Critical session validation vulnerability in auth proxy | `ACTIVE` | `VERIFIED` (SecOps) | 2026-10-02 | 2026-10-02 | `SRC-PHX-006`: "CVE-2026-9099: Improper session validation token expiration in Redis hook." | Visible to Tech Lead/Admin; completely withheld from Junior Analyst. |
| `DEC-ATL-ENGINE-SPARK` | `PRJ-ATL` | Early proposal: Spark on AWS EMR with ₹30L budget | `SUPERSEDED` | `APPROVER_AUTHORITY_UNVERIFIED` (Rahul Sharma) | 2026-07-01 | 2026-11-20 (Late Ingestion) | `SRC-ATL-004`: "preliminary recommendation from July 1, 2026 proposing Spark on AWS EMR... ₹30 Lakhs." | "Spark at ₹30L was an early July proposal, superseded by the August 15 board approval." |
| `DEC-ATL-ENGINE-SNOWFLAKE`| `PRJ-ATL` | **Approved target: Snowflake + dbt with ₹45L budget** | `APPROVED` | `AUTHORIZED_APPROVER` (Marcus Sterling, Chief Data Architect) | 2026-08-15 | 2026-08-15 | `SRC-ATL-003`: "Marcus Sterling formally approved Snowflake + dbt Cloud... authorized infrastructure budget of ₹45 Lakhs." | **"Authoritative platform is Snowflake + dbt Cloud with ₹45 Lakhs budget, approved by Marcus Sterling."** |
| `DEC-ATL-COMPRESS-GZIP` | `PRJ-ATL` | Parquet compression: GZIP | `SUPERSEDED` | `SUPERSEDED` (Priya Patel) | 2026-08-10 | 2026-08-10 | `SRC-ATL-002`: "Parquet with columnar compression." | "GZIP was valid until November 1, 2026, when it was superseded by ZSTD." |
| `DEC-ATL-COMPRESS-ZSTD` | `PRJ-ATL` | **Storage compression: ZSTD algorithm** | `APPROVED` | `AUTHORIZED_APPROVER` (Priya Patel, Tech Lead) | 2026-11-01 | 2026-11-01 | `SRC-ATL-005`: "Priya Patel approved updating historical archive Parquet compression from GZIP to ZSTD algorithm." | **"Current compression is ZSTD, superseding GZIP on Nov 1, 2026."** |
| `DEC-CDR-FRAMEWORK` | `PRJ-CDR` | **Approved mobile framework: Flutter 3.x with Dart** | `APPROVED` | `AUTHORIZED_APPROVER` (Diana Prince, Director Mobile) | 2026-09-20 | 2026-09-20 | `SRC-CDR-003`: "Diana Prince formally approved Flutter 3.x with Dart as the standard development framework for Project Cedar." | **"Authoritative framework is Flutter 3.x, approved by Diana Prince on September 20, 2026."** |
| `FACT-CDR-AUTH-SECOPS` | `PRJ-CDR` | Cedar auth: Corporate Okta SSO mandatory | `DISPUTED` | `UNVERIFIED` (Vikram Singh) | 2026-10-05 | 2026-10-05 | `SRC-CDR-004`: "All enterprise mobile clients in Project Cedar MUST authenticate strictly through Corporate Okta SSO." | **"Conflicting evidence detected: SecOps mandates Okta SSO while Field Ops mandates offline biometrics; requires review."** |
| `FACT-CDR-AUTH-FIELDOPS`| `PRJ-CDR` | Cedar auth: Offline Biometrics without SSO mandatory | `DISPUTED` | `UNVERIFIED` (James Vance) | 2026-10-05 | 2026-10-05 | `SRC-CDR-005`: "Project Cedar MUST allow technicians to unlock... using Local Device Biometrics... without requiring real-time Okta SSO." | **"Conflicting evidence detected: SecOps mandates Okta SSO while Field Ops mandates offline biometrics; requires review."** |

---

## 3. Late-Arriving Evidence Test (Project Atlas)
- **Document**: `SRC-ATL-004` (`atlas_legacy_spark_memo.txt`)
- **Valid Time**: 2026-07-01
- **Recorded Time**: 2026-11-20 (Uploaded *after* August decision)
- **Behavioral Proof**:
  - Asking *"What was the approved platform on July 15, 2026?"* returns: Preliminary discussion of Spark on EMR.
  - Asking *"What is the approved platform today?"* returns: Snowflake + dbt (₹45L), because valid_from 2026-08-15 is newer than 2026-07-01, regardless of upload date.

---

## 4. Unresolved Contradiction Test (Project Cedar)
- **Documents**: `SRC-CDR-004` vs. `SRC-CDR-005`
- **Issue**: Okta SSO vs. Offline Biometrics for field technicians.
- **Both dated**: 2026-10-05.
- **Neither has Director sign-off**.
- **Behavioral Proof**:
  - The system abstains from declaring a winner.
  - Returns `uncertainty_status: "CONFLICTING_EVIDENCE"` and `conflicting_facts`.
  - Flags that Executive Director sign-off is needed.
