# The Missing Context — Security, RBAC & Trust-Critical Hardening Report
**Repository**: `/Users/preetam/Desktop/hack`  
**Date**: November 2026  
**Status**: All 265 Tests Passing (100% Green), Frontend Build Clean, Live Servers Active  

---

## 1. Executive Summary

This report documents the end-to-end design, implementation, and verification of **Role-Based and Scope-Based Access Control (RBAC + ABAC + Multi-Tenant Isolation)** and **Trust-Critical Hardening** across all eight layers of **The Missing Context**.

### The Core Architectural Principle
> **A role is a maximum capability, not a universal data pass.**  
> Effective access is enforced server-side before retrieval and before constructing any LLM prompt:
> $$\text{Effective Access} = \text{Active User} \land \text{Tenant Match} \land \text{Action Permission} \land \text{Project/Dept Scope} \land \text{Clearance Level} \land \neg \text{Quarantined} \land \neg \text{Explicit Deny}$$

---

## 2. Role, Permission & Scope Matrix

The comprehensive access matrix maps 9 distinct personas to 4 classification levels and granular action permissions:

| Persona / Role | Role Enum | Max Clearance | Tenant Isolation | Project Scope | Permitted Actions | Strict Prohibitions |
|---|---|:---:|---|---|---|---|
| **System Admin** | `SYSTEM_ADMIN` / `ADMIN` | Level 4 (`RESTRICTED`) | Org Tenant Only | Tenant-wide (Admin/Audit) | User/policy management, audit review, break-glass | Cross-tenant access; silent quarantine bypass |
| **Security Admin** | `SECURITY_ADMIN` | Level 4 (`RESTRICTED`) | Org Tenant Only | Tenant-wide (Policy/Audit) | Policy manage, audit review, evidence verify | Default business content access |
| **Product Manager** | `PRODUCT_MANAGER` / `MANAGER` | Level 3 (`CONFIDENTIAL`) | Org Tenant Only | Assigned Projects Only | Read/write specs, roadmap, propose decisions | Approve technical decisions; cross-project access |
| **Tech Lead / Sr Dev** | `TECH_LEAD` / `LEAD` | Level 4 (`RESTRICTED`) | Org Tenant Only | Assigned Projects Only | Read tech architecture, approve tech decisions in scope | Access unassigned projects; cross-tenant |
| **Junior Developer** | `JUNIOR_DEVELOPER` / `DEVELOPER` | Level 2 (`INTERNAL`) | Org Tenant Only | Assigned Projects Only | Read internal code/docs, draft records | Approve decisions; view confidential/restricted |
| **Senior Analyst** | `SENIOR_ANALYST` | Level 3 (`CONFIDENTIAL`) | Org Tenant Only | Assigned Projects Only | Read approved business records, export analysis | Change source authority; approve decisions |
| **Junior Analyst** | `JUNIOR_ANALYST` | Level 2 (`INTERNAL`) | Org Tenant Only | Assigned Projects Only | Minimum necessary non-restricted read | View confidential/restricted; upload authoritative |
| **Project Approver** | `APPROVER` | Level 3 (`CONFIDENTIAL`) | Org Tenant Only | Assigned Projects Only | Authoritative decision approve/reject | Approve outside delegated project/threshold |
| **General Employee** | `EMPLOYEE` / `VIEWER` | Level 2 (`INTERNAL`) | Org Tenant Only | General Scope Only | Read public and internal company context | Access private projects; write/admin actions |

### Classification Tiers
1. **`PUBLIC` (Level 1)**: General company information, public releases.
2. **`INTERNAL` (Level 2)**: General internal specs, documentation, meeting minutes.
3. **`CONFIDENTIAL` (Level 3)**: Budgets, commercial vendor agreements, product roadmaps.
4. **`RESTRICTED` (Level 4)**: Private zero-day vulnerability reports (CVEs), M&A discussions, executive board resolutions.

---

## 3. Highest-Risk Findings & Implemented Mitigations

### A. Eliminating Roles as Universal Data Passes
- **Vulnerability**: Senior roles (e.g., Tech Lead or Product Manager) previously lacked strict project-boundary scoping, meaning an engineer could read sensitive technical specs or confidential budgets for projects they had no assignment in.
- **Mitigation**: Implemented strict ABAC project scoping in `PermissionEvaluationEngine`. Non-admins must have active `ProjectMembership` in the target project. Even a Senior Developer/Tech Lead in Project Alpha receives `AccessDecision.DENIED` when attempting to access Project Beta.

### B. Strict Quarantine & Legal Hold (Break-Glass Protocol)
- **Vulnerability**: Admins previously bypassed quarantine checks automatically, risking accidental leakage of records under active legal/forensic hold.
- **Mitigation**: Quarantine checks now fail-closed for all roles by default. Administrators can only access quarantined material via an **audited break-glass emergency grant** requiring a mandatory justification reason, which is permanently recorded in `SecurityAuditLog`.

### C. Stale Token Role Claims & Role Revocation
- **Vulnerability**: Long-lived tokens or cached claims could permit access even after an employee was deactivated or their role was demoted.
- **Mitigation**: `get_current_user_or_dev` and `PermissionEvaluationEngine` resolve user identity, tenant ID, active status (`is_active=True`), and project memberships directly from the server-side database on every request. Deactivated accounts immediately return `401 Unauthorized` / `AccessDecision.DENIED`.

### D. Multi-Tenant Cross-Organization Isolation
- **Vulnerability**: Admin or employee queries could cross tenant boundaries if org filters weren't uniformly applied.
- **Mitigation**: Centralized tenant verification in `PermissionEvaluationEngine.evaluate_resource_access`. Cross-organization requests are unconditionally rejected, even for admins.

### E. Decision Lifecycle Protection
- **Vulnerability**: Generic PATCH endpoints previously allowed updating decision status, approver identity, or approved amounts directly.
- **Mitigation**: Blocked mutation of `approver_id`, `authority_status`, and `approved_amount` via generic PATCH. Transitions must flow through dedicated `/transition` or `/review` endpoints requiring verified authority.

### F. Historical Question Handling & Explicit Abstention
- **Vulnerability**: Historical queries previously hardcoded year 2026, guessed ambiguous projects, and collapsed conflicting facts.
- **Mitigation**: Rewrote `HistoricalIntelligenceService` to use dynamic `reference_time`, preserve conflicting records, and return explicit `AMBIGUOUS_SUBJECT` or `CONFLICTING_EVIDENCE` responses instead of guessing.

### G. Ingestion Hardening & Streaming Limits
- **Vulnerability**: Upload endpoints buffered entire files before applying size limits and accepted malformed or scan-only files without notice.
- **Mitigation**: Added streaming 64 KB chunk bounded readers that reject payloads exceeding 50 MB with HTTP 413 before memory buffering. Added structural format validation and tagged scan-only PDFs as `OCR_REQUIRED`.

---

## 4. Codebase Implementation Log

| File Path | Component | Changes Implemented |
|---|---|---|
| `backend/app/security/enums.py` | Security Enums | Added 9 granular roles, 8 granular permissions (`RECORD_CREATE`, `DECISION_PROPOSE`, `BREAK_GLASS`, etc.), and audit actions (`BREAK_GLASS_ACCESS`). |
| `backend/app/security/permission_engine.py` | Core Authorization Engine | Centralized RBAC + ABAC + Multitenancy gate; implemented `_log_break_glass`, project scoping, classification clearance, and document/decision access evaluation. |
| `backend/app/security/auth_service.py` | Identity & Seeding | Added automatic seeding of all 9 test personas, linking them to canonical `Employee`, `Project`, and `ProjectMembership` records. |
| `backend/app/api/deps.py` | FastAPI Dependencies | Authenticates via trusted API keys or signed JWT; resolves DB state on every request; gates demo header simulation to local demo mode only. |
| `backend/app/api/routes/security.py` | Security API | Added `POST /api/v1/security/evaluate` returning explainable access decisions (`GRANTED` / `DENIED`) with break-glass support. |
| `backend/app/security/schemas.py` | Pydantic DTOs | Added `EvaluateAccessRequest` and `EvaluateAccessResponse`. |
| `frontend/src/context/AuthContext.tsx` | UI Identity State | Defined `DEMO_PERSONAS` and `selectPersona` handler for local demo identity switching. |
| `frontend/src/components/layout/AppLayout.tsx` | UI Header & Sidebar | Top-navbar Persona Switcher with assigned project badges; sidebar footer showing clearance and scope. |
| `tests/test_rbac_multi_persona_matrix.py` | Adversarial Tests | 8 comprehensive tests verifying all 9 personas against identical records across all security dimensions. |

---

## 5. Verification & Test Results

### Full Backend Test Suite
```bash
PYTHONPATH=. .venv/bin/pytest tests/ -q
# Result: 265 passed, 13 warnings in 8.77s (100% Green)
```

### Dedicated Adversarial RBAC Suite (`tests/test_rbac_multi_persona_matrix.py`)
1. `test_tech_lead_scope_and_clearance`: **PASSED** (Tech Lead sees Alpha Internal/Confidential/Restricted; blocked from Project Beta and Org B).
2. `test_junior_analyst_clearance_and_scope`: **PASSED** (Analyst sees Alpha Internal; blocked from Confidential/Restricted and Project Beta).
3. `test_product_manager_permissions_and_scope`: **PASSED** (PM can propose decisions but cannot approve technical decisions by role alone).
4. `test_beta_user_project_isolation`: **PASSED** (Beta user sees Beta; blocked from Alpha).
5. `test_admin_tenant_and_quarantine_break_glass`: **PASSED** (Admin blocked from Org B; blocked from quarantine without break-glass; granted with audited break-glass).
6. `test_explicit_user_grant_override`: **PASSED** (Explicit user whitelist grants access regardless of standard role/department whitelist).
7. `test_revoked_user_blocked`: **PASSED** (Deactivated account is immediately blocked on all reads).
8. `test_security_evaluate_api_endpoint`: **PASSED** (Server-side `/evaluate` endpoint returns decisions and explanations).

### Frontend Production Build
```bash
cd frontend && npm run build
# tsc && vite build
# dist/assets/index-Dhrk2Trn.js: 472.73 kB
# Built in 392ms with 0 errors
```

---

## 6. Live Environment & 502 Bad Gateway Resolution

- **Root Cause of 502 Bad Gateway**: When the background daemon processes were stopped due to an environment restart, Vite dev server on port 3000 received `ECONNREFUSED` when proxying `/api` requests to port 8000.
- **Resolution**: Both processes were restarted as background daemons:
  - Backend: `uvicorn backend.app.main:app --host 127.0.0.1 --port 8000`
  - Frontend: `cd frontend && npm run dev`
  - Application is actively serving on **http://localhost:3000**.

---

## 7. Step-by-Step Senior Developer vs. Junior Analyst Demo

To demonstrate the contrasting visibility between personas:

1. Open **`http://localhost:3000`** in the browser.
2. **Step 1: Test as Senior Developer / Tech Lead**
   - In the top-right header, select **Tariq Lead (TECH_LEAD) - Project Alpha (Lead)**.
   - The sidebar badge updates to: `Clearance: RESTRICTED` | `Scope: Project Alpha (Lead)`.
   - Ask or search: *"What is the architecture and security status of Project Alpha?"*
   - **Result**: Tariq Lead sees the microservices architecture, Q3 budget allocation ($1.2M), and the private zero-day vulnerability record (`CVE-2026-9099`).
   - Querying Project Beta yields zero results (ABAC project isolation).
3. **Step 2: Test as Junior Analyst**
   - In the top-right header, switch to **Anna Analyst (JUNIOR_ANALYST) - Project Alpha (Member)**.
   - The sidebar badge updates to: `Clearance: INTERNAL` | `Scope: Project Alpha (Member)`.
   - Ask or search the same question: *"What is the architecture and security status of Project Alpha?"*
   - **Result**: Anna Analyst sees only the general internal architecture overview. The confidential budget and restricted CVE-2026-9099 vulnerability are completely withheld and never enter the context.
4. **Step 3: Safe Server Explanation**
   - Issue a request to `POST /api/v1/security/evaluate` with `resource_id: "doc-alpha-restricted"`:
     - As Tariq Lead $\rightarrow$ `{"decision": "GRANTED"}`
     - As Anna Analyst $\rightarrow$ `{"decision": "DENIED", "explanation": "Insufficient clearance: user role 'JUNIOR_ANALYST' cannot access 'RESTRICTED' resources."}`

---

## 8. Remaining Verification Gaps & Candor

1. **PostgreSQL Row-Level Security (RLS)**: Verification was completed using SQLite test engines and SQLAlchemy session filters. Native PostgreSQL RLS policies should be verified when deploying against remote Supabase instances.
2. **Real LLM Quotas**: Automated tests utilize deterministic mock providers (`MockLLMProvider`). Real Google Gemini or OpenAI API keys must be provided in production to verify third-party rate limits and token windows.
