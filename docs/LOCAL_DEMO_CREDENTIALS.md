# Local Demo Credentials & Authentication Guide

> [!IMPORTANT]
> **Local Demo Use Only**: These accounts and credentials exist strictly for local demonstration and automated evaluation. They are disabled in production mode.

All local demo accounts share the standard password:
```text
MissingContext2026!
```

---

## Seeded Demo Personas

| Username | Role | Full Name & Title | Tenant / Org | Clearance | Scoped Project(s) | Description / Test Purpose |
|---|---|---|---|---|---|---|
| `admin_a` | `ADMIN` | Alice Admin | `org-acme` | **RESTRICTED** (Level 4) | All Projects (Global) | System Administrator: manage users, policies, audit logs, and global project resources. Cannot cross tenant boundaries without audit. |
| `tech_lead_alpha` | `TECH_LEAD` | Tariq Vance (Tech Lead) | `org-acme` | **RESTRICTED** (Level 4) | `prj-alpha`, `prj-phoenix` (Lead) | Senior Developer & Tech Lead: can propose changes, read restricted CVE reports and architecture specs for assigned projects. |
| `jr_dev_alpha` | `JUNIOR_DEVELOPER` | Dave Junior | `org-acme` | **INTERNAL** (Level 2) | `prj-alpha`, `prj-phoenix` (Dev) | Junior Developer: can view internal project code and specs, create draft proposals; cannot approve decisions or access restricted records. |
| `pm_alpha` | `PRODUCT_MANAGER` | Paula Product | `org-acme` | **CONFIDENTIAL** (Level 3) | `prj-alpha`, `prj-phoenix` (Owner) | Product Manager: can propose decisions, view confidential budget metrics; cannot approve technical decisions by role alone. |
| `jr_analyst_alpha` | `JUNIOR_ANALYST` | Anna Analyst | `org-acme` | **INTERNAL** (Level 2) | `prj-alpha`, `prj-phoenix` (Member) | Junior Analyst: minimum necessary internal context; strictly denied on confidential budgets and restricted security audits. |
| `beta_user` | `DEVELOPER` | Ben Cedar / Ben Beta | `org-acme` | **INTERNAL** (Level 2) | `prj-beta`, `prj-cedar` (Member) | Scoped Developer: assigned to Cedar/Beta only; strictly denied on Phoenix and Atlas records (ABAC project isolation). |
| `revoked_user` | `EMPLOYEE` | Ron Revoked (Deactivated) | `org-acme` | None | None | **Deactivated Account**: strictly rejected by `/security/login` (HTTP 401: Account is disabled). Proves fail-closed deactivation enforcement. |

---

## Authentication Flow

1. **Sign In**: Send `POST /api/v1/security/login` with `username` and `password`.
2. **JWT Issuance**: Backend validates server-side active status and issues a signed, cryptographic JWT bearer token (`HS256`, 24-hour expiry).
3. **Protected Calls**: Include header `Authorization: Bearer <token>` on all requests.
4. **Identity Verification**: Backend verifies token signature, expiration, issuer, audience, and active user record in `backend/app/api/deps.py`. Spoofed client-side role headers are completely ignored when a Bearer token is present.
