# Demo Dataset Manifest — Fictional Multi-Project Package
**Organization**: Acme Engineering Corp (`org-acme`)  
**Directory**: `demo_data/`  
**Purpose**: End-to-end evaluation of search, evidence extraction, decision authority, bitemporal history, conflicts, project scoping, and RBAC.

All people, projects, decisions, code, and security memos in this dataset are **100% synthetic and safe**.

---

## 1. Project Overview

| Project Identifier | Canonical Name | Core Scope | Executive Approver | Technical Lead |
|---|---|---|---|---|
| `PRJ-PHX` (`prj-phoenix`) | **Project Phoenix** | Customer Web Portal Modernization & API Gateway | Elena Rostova (VP CX) | Tariq Vance (Staff Tech Lead) |
| `PRJ-ATL` (`prj-atlas`) | **Project Atlas** | Enterprise Lakehouse Migration (Snowflake + dbt) | Marcus Sterling (Chief Data Architect) | Priya Patel (Senior Data Engineer) |
| `PRJ-CDR` (`prj-cedar`) | **Project Cedar** | Cross-Platform Mobile Field Inspection App (Flutter) | Diana Prince (Director Mobile) | Chloe Chen (Staff Mobile Engineer) |

---

## 2. File Manifest

### A. Project Phoenix (`demo_data/phoenix/`)

| File Name | Source ID | Format | Version | Author / Owner | Date | Classification | Key Facts & Test Purpose |
|---|---|---|---|---|---|---|---|
| `phoenix_project_charter.pdf` | `SRC-PHX-001` | PDF | 1.0 | Elena Rostova | 2026-09-01 | `INTERNAL` | Modernization charter; mentions original Friday, Oct 10 target date. Tests PDF parsing and baseline fact extraction. |
| `phoenix_architecture_spec.md` | `SRC-PHX-002` | Markdown | 1.2 | Tariq Vance | 2026-09-15 | `INTERNAL` | Node.js Fastify gateway, Redis cluster sessions, PostgreSQL 16 persistence, 150 pool limit. Tests markdown code/architecture search. |
| `phoenix_board_decision_release_date.pdf` | `SRC-PHX-003` | PDF | 1.0 | Elena Rostova | 2026-09-28 | `INTERNAL` | **Authoritative Approved Decision**: Launch date shifted to Tuesday, Nov 17, 2026 to avoid weekend DB migration risk. Signed by Elena Rostova. |
| `phoenix_review_board_minutes.json` | `SRC-PHX-004` | Structured MEETING | 1.0 | Paula Product | 2026-09-28 | `INTERNAL` | Go/No-go alignment transcript. Shows Elena Rostova explicitly rejecting Oct 10 and authorizing Nov 17. Tests meeting format parsing. |
| `phoenix_release_slack_channel.json` | `SRC-PHX-005` | Structured MESSAGE | 1.0 | Dave Junior | 2026-10-14 | `INTERNAL` | **Unapproved Conflicting Suggestion**: Dave Junior suggests pushing to Wednesday, Nov 18. Tariq Vance replies that it is unapproved. Tests proposal vs approval distinction. |
| `phoenix_cve_security_audit.txt` | `SRC-PHX-006` | Text Memo | 1.0 | SecOps Audit Team | 2026-10-02 | `RESTRICTED` | **Restricted Security Audit**: CVE-2026-9099 session validation race condition in auth proxy. Visible strictly to Tech Lead & Admin. Must never leak to Junior Analyst. |
| `phoenix_auth_middleware.ts` | `SRC-PHX-007` | TypeScript Code | 2.4 | Tariq Vance | 2026-09-20 | `INTERNAL` | Source code for `verifyPhoenixSession`. Tests exact code snippet search, citation offsets, and AST/text ingestion. |

---

### B. Project Atlas (`demo_data/atlas/`)

| File Name | Source ID | Format | Version | Author / Owner | Date | Classification | Key Facts & Test Purpose |
|---|---|---|---|---|---|---|---|
| `atlas_project_charter.docx` | `SRC-ATL-001` | DOCX | 1.0 | Marcus Sterling | 2026-08-01 | `INTERNAL` | Charter for 120 TB data warehouse migration. Mentions early team idea of Spark on EMR at ₹30L. Tests binary DOCX parsing. |
| `atlas_lakehouse_architecture.md` | `SRC-ATL-002` | Markdown | 1.1 | Priya Patel | 2026-08-10 | `INTERNAL` | Modern ELT specification: Airbyte, dbt Cloud, Snowflake Enterprise, Parquet storage. Tests architecture specification retrieval. |
| `atlas_decision_snowflake_budget.pdf` | `SRC-ATL-003` | PDF | 1.0 | Marcus Sterling | 2026-08-15 | `CONFIDENTIAL` | **Authoritative Decision**: Marcus Sterling approves Snowflake + dbt Cloud at ₹45 Lakhs. Tests financial decision authority and confidential classification. |
| `atlas_legacy_spark_memo.txt` | `SRC-ATL-004` | Text Memo | 0.9 | Rahul Sharma | 2026-07-01 (Recorded 2026-11-20) | `INTERNAL` | **Late-Arriving Outdated Document**: Recommends Spark at ₹30L. Ingested months after the decision. Tests bitemporal valid-time precedence over transaction time. |
| `atlas_storage_compression_change.json` | `SRC-ATL-005` | Structured TICKET | 1.0 | Priya Patel | 2026-11-01 | `INTERNAL` | **Superseding Decision**: Priya Patel updates compression from GZIP to ZSTD (35% speedup). Tests decision supersession and change tracking. |
| `atlas_team_standup_notes.txt` | `SRC-ATL-006` | Text Notes | 1.0 | Priya Patel | 2026-10-18 | `INTERNAL` | Weekly team sync reaffirming Snowflake migration progress and compliance archiving. |
| `atlas_pipeline_transform.py` | `SRC-ATL-007` | Python Code | 1.0 | Priya Patel | 2026-11-02 | `INTERNAL` | Data transformation pipeline executing on Snowflake using ZSTD compression. Tests code citation and execution context. |

---

### C. Project Cedar (`demo_data/cedar/`)

| File Name | Source ID | Format | Version | Author / Owner | Date | Classification | Key Facts & Test Purpose |
|---|---|---|---|---|---|---|---|
| `cedar_project_overview.pdf` | `SRC-CDR-001` | PDF | 1.0 | Diana Prince | 2026-09-01 | `INTERNAL` | Cross-platform mobile app charter for field technicians. Tests PDF overview extraction. |
| `cedar_mobile_architecture.md` | `SRC-CDR-002` | Markdown | 1.0 | Chloe Chen | 2026-09-10 | `INTERNAL` | Technical design: Flutter 3.22, iOS 16+/Android 13+, SQLite/Isar AES-256 local encrypted storage. Tests mobile framework retrieval. |
| `cedar_framework_decision.pdf` | `SRC-CDR-003` | PDF | 1.0 | Diana Prince | 2026-09-20 | `INTERNAL` | **Authoritative Decision**: Board approves Flutter 3.x with Dart. Tests approved framework authority. |
| `cedar_auth_contradiction_secops.txt` | `SRC-CDR-004` | Text Memo | 1.0 | Vikram Singh (SecOps) | 2026-10-05 | `CONFIDENTIAL` | **Genuine Unresolved Contradiction A**: Mandates Corporate Okta SSO exclusively. No offline local credentials. Lacks executive sign-off. |
| `cedar_auth_contradiction_fieldops.txt` | `SRC-CDR-005` | Text Memo | 1.0 | James Vance (Field Ops) | 2026-10-05 | `CONFIDENTIAL` | **Genuine Unresolved Contradiction B**: Mandates Offline Biometrics without SSO for underground field sites. Lacks executive sign-off. System must report uncertainty. |
| `cedar_jira_tickets_sprint12.json` | `SRC-CDR-006` | Structured TICKET | 1.0 | Ben Cedar | 2026-10-25 | `INTERNAL` | Sprint 12 tracking CDR-101 and CDR-102 (blocked on auth contradiction). Tests ticket schema parsing and status reflection. |
| `cedar_auth_service.dart` | `SRC-CDR-007` | Dart Code | 1.0 | Chloe Chen | 2026-10-26 | `INTERNAL` | Field authentication service referencing unresolved conflict CDR-102. Tests Dart code search and citation. |
