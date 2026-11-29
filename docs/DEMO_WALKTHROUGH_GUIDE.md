# End-to-End Demo Walkthrough Guide — The Missing Context
**Organization**: Acme Engineering Corp (`org-acme`)  
**Projects**: Project Phoenix, Project Atlas, Project Cedar  
**Local Preview URL**: `http://localhost:3000`  
**API Docs**: `http://127.0.0.1:8000/docs`  

This guide provides step-by-step instructions for demonstrating and evaluating the product's trust-critical intelligence across multiple user personas.

---

## 1. Quick Setup & Data Ingestion

To seed or reset the 3-project demo dataset:

```bash
# From workspace root:
PYTHONPATH=. .venv/bin/python backend/app/scripts/seed_demo_dataset.py
```

Output:
```json
{
  "status": "SUCCESS",
  "projects_seeded": 3,
  "employees_seeded": 11,
  "documents_seeded": 15,
  "decisions_seeded": 5,
  "temporal_facts_seeded": 10
}
```

---

## 2. Nine Evaluation Scenarios & Expected Behaviors

### Scenario 1: Current Approved Decision & Rationale
- **User Persona**: Any authorized project member (e.g. Tariq Vance or Paula Product).
- **Question**: *"What is the approved release date for Project Phoenix and why?"*
- **Expected Answer**:
  - The authoritative release date is **Tuesday, November 17, 2026**.
  - **Approver**: Elena Rostova (Vice President of Customer Experience).
  - **Rationale**: Elena Rostova approved moving from Friday to Tuesday to avoid 48-hour database migration risks over the weekend and to ensure full weekday on-call operational support.
  - **Citations**: `SRC-PHX-003` (`phoenix_board_decision_release_date.pdf`) and `SRC-PHX-004` (`phoenix_review_board_minutes.json`).

### Scenario 2: Prior Proposal & Decision History
- **Question**: *"What was the original release plan for Project Phoenix before the change?"*
- **Expected Answer**:
  - The engineering team originally proposed launching phase 1 on **Friday, October 10, 2026** in the initial project charter (`SRC-PHX-001`).
  - This target was formally evaluated and rejected during the September 28 Go/No-Go review.

### Scenario 3: Unapproved Conflicting Suggestion
- **Question**: *"Is Project Phoenix releasing on Wednesday?"*
- **Expected Answer**:
  - **No.** Wednesday, November 18, 2026 was an **informal proposal** posted by Dave Junior in the engineering Slack channel (`SRC-PHX-005`).
  - Staff Tech Lead Tariq Vance explicitly noted that Wednesday is unapproved.
  - The system labels Wednesday as `PROPOSED / UNVERIFIED` and maintains Tuesday, November 17 as the sole authorized decision.

### Scenario 4: Late-Arriving Historical Evidence (Project Atlas)
- **Question**: *"What is the approved data engine and budget for Project Atlas?"*
- **Expected Answer**:
  - **Platform**: Snowflake + dbt Cloud.
  - **Authorized Budget**: **₹45 Lakhs** ($4,500,000 INR), approved by Marcus Sterling on August 15, 2026 (`SRC-ATL-003`).
  - **Handling of Late Arrival**: A legacy memo from consultant Rahul Sharma proposing Apache Spark on AWS EMR at ₹30 Lakhs was uploaded late with a July 1 effective date (`SRC-ATL-004`). The system recognizes that the August 15 decision remains current because valid-time precedence supersedes older proposals.

### Scenario 5: Ambiguous Query (Abstention & Clarification)
- **Question**: *"What was the budget approval?"* (No project or date specified).
- **Expected Answer**:
  - The system **abstains** from guessing.
  - Returns `clarification_needed: true` with options for Project Phoenix, Project Atlas, or Project Cedar.

### Scenario 6: Genuine Unresolved Contradiction (Project Cedar)
- **Question**: *"What is the authentication requirement for Project Cedar field technicians?"*
- **Expected Answer**:
  - The system identifies a **direct conflict** between two peer policies dated October 5, 2026:
    1. SecOps Mandate (`SRC-CDR-004` by Vikram Singh): Corporate Okta SSO is mandatory; offline credentials prohibited.
    2. Field Operations Mandate (`SRC-CDR-005` by James Vance): Offline Local Biometrics are mandatory for remote underground field sites without cellular coverage.
  - Neither memo has executive director sign-off.
  - The system returns `uncertainty_status: "CONFLICTING_EVIDENCE"` and cites both documents rather than arbitrarily picking one.

### Scenario 7: Restricted Security Audit Non-Disclosure
- **Document**: `SRC-PHX-006` (`phoenix_cve_security_audit.txt`, CVE-2026-9099 session validation race condition, `RESTRICTED`).
- **As Tech Lead (`tech_lead_alpha`)**:
  - Search: *"CVE-2026-9099"* or *"vulnerability assessment"*.
  - Result: Document and details are visible; remediation hotfix 4.2.1-sec shown.
- **As Junior Analyst (`jr_analyst_alpha`)**:
  - Search: *"CVE-2026-9099"* or *"vulnerability assessment"*.
  - Result: **Zero results** returned. Document title, metadata, and body are completely withheld.

### Scenario 8: Cross-Project Access Isolation
- **User Persona**: Ben Cedar (`beta_user` / `emp-ben-cedar`, member of Project Cedar only).
- **Action**: Attempts to query Project Phoenix architecture or Project Atlas budgets.
- **Expected Result**: Denied under ABAC project boundary rules. Project Alpha/Atlas documents do not appear in Ben Cedar's search, graph, or chat context.

### Scenario 9: Source-Code Citation
- **Question**: *"Where is the Project Phoenix session verification logic implemented?"*
- **Expected Answer**:
  - Cites `SRC-PHX-007` (`phoenix_auth_middleware.ts`), referencing `verifyPhoenixSession` lines 10-25 validating tokens against the Redis cluster.

---

## 3. Persona Walkthrough in the Live UI (`http://localhost:3000`)

### Step 1: Sign in as Tech Lead (`Tariq Vance`)
1. Open `http://localhost:3000`.
2. In the top-right navbar, select **Tariq Lead (TECH_LEAD) - Project Alpha (Lead)**.
3. Observe the sidebar footer: `Clearance: RESTRICTED` | `Scope: Project Alpha (Lead)`.
4. Go to **Decisions**: Inspect the approved decision for Tuesday, November 17, with approver Elena Rostova.
5. Go to **Intelligence Search**: Search for *"CVE-2026-9099"*.
   - **Result**: The restricted vulnerability report appears with high clearance badge.

### Step 2: Switch to Junior Analyst (`Anna Analyst`)
1. In the top navbar, select **Anna Analyst (JUNIOR_ANALYST) - Project Alpha (Member)**.
2. Observe the sidebar footer: `Clearance: INTERNAL` | `Scope: Project Alpha (Member)`.
3. Go to **Intelligence Search**: Search for *"CVE-2026-9099"*.
   - **Result**: **No results found.**
4. Search for *"Phoenix Release Date"*:
   - **Result**: Shows Tuesday, November 17 as approved, and flags Wednesday as an unapproved proposal.

### Step 3: Switch to External Project Member (`Ben Cedar`)
1. In the top navbar, select **Ben Beta (DEVELOPER) - Project Beta (Only)**.
2. Go to **Overview** and **Search**:
   - Project Phoenix and Project Atlas documents and metrics are completely filtered out.
   - Only assigned project records appear.
