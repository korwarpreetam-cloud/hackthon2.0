# Role-Based & Scope-Based Access Control (RBAC + ABAC) Matrix
## The Missing Context — Organizational Intelligence Platform

### 1. Architectural Philosophy
In The Missing Context, **a role is a maximum capability, not a universal data pass**. Access is strictly evaluated via a server-side multi-layer gate:

$$\text{Effective Access} = \text{Active Account} \land \text{Tenant Match} \land \text{Action Permission} \land \text{Project/Dept Scope} \land \text{Classification Clearance} \land \neg \text{Quarantined/Denied}$$

---

### 2. Role Definitions

| Role Identifier | Role Name | Primary Purpose | Maximum Clearance | Tenant Scope | Project Scope |
|---|---|---|---|---|---|
| `SYSTEM_ADMIN` / `ADMIN` | System Administrator | Manage users, roles, policies, audits, system configuration. Content access requires explicit administrative policy or break-glass emergency authorization. | Level 4 (`RESTRICTED`) | Org Tenant Only (No Cross-Tenant) | Tenant-wide (Admin/Audit) |
| `SECURITY_ADMIN` | Security Administrator | Manage classification and access policies, investigate audit logs. No default access to sensitive business records unless explicitly granted. | Level 4 (`RESTRICTED`) | Org Tenant Only | Tenant-wide (Policy/Audit) |
| `PRODUCT_MANAGER` / `MANAGER` | Product Manager | Read/write product specs, requirements, roadmaps, and propose decisions for assigned projects. Cannot approve technical/security data or cross-project data by role alone. | Level 3 (`CONFIDENTIAL`) | Org Tenant Only | Assigned Projects Only |
| `TECH_LEAD` / `LEAD` | Senior Developer / Tech Lead | Read technical architecture, decisions, incidents, and history for led/assigned projects. Propose changes; cannot access unrelated projects. | Level 4 (`RESTRICTED` in assigned projects) | Org Tenant Only | Assigned Projects Only |
| `DEVELOPER` / `JUNIOR_DEVELOPER` | Junior Developer | Read internal technical context for assigned projects; create drafts and comments; cannot approve authoritative decisions or view restricted content. | Level 2 (`INTERNAL`) | Org Tenant Only | Assigned Projects Only |
| `SENIOR_ANALYST` | Senior Analyst | Read approved business and project records in assigned scope; produce analyses and cross-cutting insights; cannot change source authority. | Level 3 (`CONFIDENTIAL`) | Org Tenant Only | Assigned Projects Only |
| `JUNIOR_ANALYST` | Junior Analyst | Read minimum necessary non-restricted records in assigned projects; cannot view restricted/confidential data or upload authoritative records. | Level 2 (`INTERNAL`) | Org Tenant Only | Assigned Projects Only |
| `APPROVER` | Project Owner / Approver | Approve/reject decisions only within explicit configured authority, scope, financial threshold, and time window. Job title alone does not establish approval authority. | Level 3 (`CONFIDENTIAL`) | Org Tenant Only | Assigned Projects Only |
| `EMPLOYEE` / `VIEWER` | General Employee / Viewer | Read general public and internal company context; no write, approval, or administrative capability. | Level 2 (`INTERNAL`) | Org Tenant Only | General Scope (No Private Projects) |

---

### 3. Granular Permission Mapping

| Action / Capability | `ADMIN` | `SECURITY_ADMIN` | `PRODUCT_MANAGER` | `TECH_LEAD` | `DEVELOPER` | `SENIOR_ANALYST` | `JUNIOR_ANALYST` | `APPROVER` | `EMPLOYEE` |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **Upload Source Records** (`RECORD_CREATE`) | Yes | No | Yes (assigned) | Yes (assigned) | Yes (drafts) | No | No | No | No |
| **Edit Metadata** (`METADATA_EDIT`) | Yes | Yes (policy) | Yes (assigned) | Yes (assigned) | No | No | No | No | No |
| **Add Comments/Analysis** (`COMMENT_CREATE`) | Yes | Yes | Yes | Yes | Yes | Yes | Yes | Yes | No |
| **Propose Decisions** (`DECISION_PROPOSE`) | Yes | No | Yes | Yes | No | No | No | No | No |
| **Approve Decisions** (`DECISION_APPROVE`) | Break-glass | No | No | Within scope | No | No | No | Yes (delegated) | No |
| **Verify Evidence** (`EVIDENCE_VERIFY`) | Yes | Yes | No | Yes (assigned) | No | Yes (assigned) | No | Yes | No |
| **Read `PUBLIC`** | Yes | Yes | Yes | Yes | Yes | Yes | Yes | Yes | Yes |
| **Read `INTERNAL`** | Yes | Yes | Yes (assigned) | Yes (assigned) | Yes (assigned) | Yes (assigned) | Yes (assigned) | Yes (assigned) | Yes (general) |
| **Read `CONFIDENTIAL`** | Break-glass | Yes (audit) | Yes (assigned) | Yes (assigned) | No | Yes (assigned) | No | Yes (assigned) | No |
| **Read `RESTRICTED`** | Break-glass | Break-glass | No | Yes (assigned lead) | No | No | No | No | No |
| **Read Graph & History** (`GRAPH_READ`) | Yes | Yes | Yes (assigned) | Yes (assigned) | Yes (assigned) | Yes (assigned) | Yes (assigned) | Yes (assigned) | General only |
| **Manage Policies & Users** (`POLICY_MANAGE`) | Yes | Yes | No | No | No | No | No | No | No |
| **View Audit Logs** (`AUDIT_VIEW`) | Yes | Yes | No | No | No | No | No | No | No |
| **Export Data** (`DATA_EXPORT`) | Yes | Yes | Yes (assigned) | Yes (assigned) | No | Yes (assigned) | No | No | No |
| **Break-Glass Emergency** (`BREAK_GLASS`) | Audited | Audited | No | No | No | No | No | No | No |

---

### 4. Classification Levels

1. **`PUBLIC` (Level 1)**: Generally available organizational information, press releases, public announcements.
2. **`INTERNAL` (Level 2)**: Standard internal company documentation, team sprint notes, general guidelines. Accessible to all active employees.
3. **`CONFIDENTIAL` (Level 3)**: Business roadmaps, financial budgets, contractor agreements, strategic analyses. Requires membership in the owning project or department.
4. **`RESTRICTED` (Level 4)**: Critical infrastructure secrets, security audit CVEs, executive board resolutions, M&A discussions. Restricted strictly to project tech leads, security officers, or explicit user whitelists.

---

### 5. Multi-Tenant & Scope Enforcement Rules

1. **Tenant Isolation**:
   - `UserAccount.organization_id` MUST match `Resource.organization_id`.
   - Admin cannot cross tenant boundaries under any circumstances.
2. **Project Scope Isolation**:
   - For any resource tagged with a `project_id`, non-admin users MUST have an active `ProjectMembership` row linking `employee_id` to that `project_id`.
   - A Senior Developer / Tech Lead in **Project Alpha** CANNOT access documents, decisions, or timeline events in **Project Beta** unless also a member of Project Beta.
3. **Explicit User Whitelist**:
   - If a user is explicitly listed in `DocumentAccessPolicy.allowed_users`, they may access the document regardless of standard role/department whitelist, provided tenant matches and account is active.
4. **Break-Glass Emergency Access**:
   - When an administrator requires emergency access to quarantined or restricted records, they must submit a `break_glass` payload: `reason`, `authorized_by`, `expiry_seconds`.
   - The action is immediately recorded in `SecurityAuditLog` with action `BREAK_GLASS_ACCESS`.
5. **Prompt Injection & AI Context Isolation**:
   - Prior to constructing any LLM prompt, context items are filtered by the caller's server-verified access.
   - Any document containing prompt injection patterns is flagged, quarantined, and prohibited from entering model prompts.
