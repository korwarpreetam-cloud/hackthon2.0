"""
Generator for synthetic demo source files for The Missing Context.
Generates balanced, multi-format artifacts across Project Phoenix, Atlas, and Cedar.
Produces valid PDFs (via PyMuPDF), DOCX (via python-docx), Markdown, JSON, and source code.
All data is 100% fictional and safe.
"""

import os
import json
import fitz  # PyMuPDF
import docx

DEMO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "demo_data"))


def create_pdf(path: str, title: str, paragraphs: list):
    doc = fitz.open()
    page = doc.new_page()
    # Title
    page.insert_text((50, 60), title, fontsize=16, fontname="helv", color=(0.1, 0.2, 0.4))
    y = 90
    for para in paragraphs:
        if y > 750:
            page = doc.new_page()
            y = 50
        rect = fitz.Rect(50, y, 550, y + 100)
        page.insert_textbox(rect, para, fontsize=10, fontname="helv")
        y += 70
    doc.save(path)
    doc.close()


def create_docx(path: str, title: str, paragraphs: list):
    doc = docx.Document()
    doc.add_heading(title, 0)
    for p in paragraphs:
        doc.add_paragraph(p)
    doc.save(path)


def main():
    os.makedirs(os.path.join(DEMO_DIR, "phoenix"), exist_ok=True)
    os.makedirs(os.path.join(DEMO_DIR, "atlas"), exist_ok=True)
    os.makedirs(os.path.join(DEMO_DIR, "cedar"), exist_ok=True)

    # --------------------------------------------------------------------------
    # 1. PROJECT PHOENIX (Customer Portal Modernization)
    # --------------------------------------------------------------------------
    create_pdf(
        os.path.join(DEMO_DIR, "phoenix", "phoenix_project_charter.pdf"),
        "Project Phoenix — Customer Portal Modernization Charter",
        [
            "Document ID: DOC-PHX-001 | Organization: Acme Engineering Corp | Classification: INTERNAL",
            "Project Code: PRJ-PHX | Canonical Name: Project Phoenix | Status: ACTIVE",
            "Executive Sponsor: Elena Rostova (VP Customer Experience) | Tech Lead: Tariq Vance",
            "Objective: Complete architectural modernization of the customer web portal. Transitioning legacy monolithic frontends to modern modular micro-frontends with unified GraphQL API gateway.",
            "Initial Plan: Engineering proposed launching phase 1 on Friday, October 10, 2026. Key dependencies include database schema consolidation and session cluster failover.",
            "Key Milestones: Milestone 1 API Gateway MVP (Done); Milestone 2 Payment Service Integration (In Progress); Milestone 3 Production Rollout.",
        ],
    )

    with open(os.path.join(DEMO_DIR, "phoenix", "phoenix_architecture_spec.md"), "w") as f:
        f.write("""# Project Phoenix — Technical Architecture Specification
**Document ID**: DOC-PHX-002  
**Author**: Tariq Vance (Senior Staff Tech Lead)  
**Date**: 2026-09-15  
**Classification**: INTERNAL  
**Project**: PRJ-PHX  

## 1. System Overview
Project Phoenix introduces a high-availability Customer Experience Gateway orchestrating account management, billing dashboards, and order tracking.

## 2. Infrastructure Standards
- **Runtime**: Node.js 20 LTS with TypeScript.
- **Gateway**: Fastify reverse proxy routing to gRPC backend microservices.
- **Session Layer**: Redis Cluster with replication across availability zones.
- **Data Persistence**: PostgreSQL 16 with Read Replicas.

## 3. Deployment Constraints
To prevent race conditions during large customer traffic bursts, the database connection pool must maintain max 150 active connections per worker instance.
""")

    create_pdf(
        os.path.join(DEMO_DIR, "phoenix", "phoenix_board_decision_release_date.pdf"),
        "Executive Review Board Decision: Project Phoenix Launch Schedule",
        [
            "Document ID: DEC-PHX-2026-01 | Classification: INTERNAL | Date: 2026-09-28",
            "Decision Authority: Elena Rostova, Vice President of Customer Experience",
            "Canonical Action: APPROVE_LAUNCH_DATE | Status: APPROVED",
            "Decision Summary: The Executive Review Board formally approved shifting the Project Phoenix general release date to Tuesday, November 17, 2026.",
            "Rationale: The original proposal of Friday, October 10 was rejected due to risk of weekend database migration freezes and critical third-party billing audit dependencies.",
            "Conditions: Database migration freeze begins Saturday, November 14 at 22:00 UTC. Rollback contingency plan must be validated by Tariq Vance prior to November 10.",
            "Sign-off: Approved and authorized by Elena Rostova (VP Customer Experience) on September 28, 2026.",
        ],
    )

    with open(os.path.join(DEMO_DIR, "phoenix", "phoenix_review_board_minutes.json"), "w") as f:
        json.dump({
            "source_id": "SRC-PHX-MEET-01",
            "document_id": "DOC-PHX-004",
            "meeting_title": "Project Phoenix Go/No-Go Alignment Review",
            "date": "2026-09-28T14:30:00Z",
            "classification": "INTERNAL",
            "organizer": "Paula Product",
            "attendees": [
                {"name": "Elena Rostova", "role": "VP Customer Experience"},
                {"name": "Tariq Vance", "role": "Tech Lead"},
                {"name": "Paula Product", "role": "Product Manager"},
                {"name": "Dave Junior", "role": "Junior Developer"},
                {"name": "Anna Analyst", "role": "Junior Analyst"}
            ],
            "discussion": [
                {"speaker": "Paula Product", "text": "We reviewed the Friday Oct 10 target. Engineering expresses concern about the 48-hour database migration."},
                {"speaker": "Tariq Vance", "text": "Launching on Friday introduces high operational risk if customer failover fails over the weekend."},
                {"speaker": "Elena Rostova", "text": "I authorize moving the launch date to Tuesday, November 17, 2026. This gives us full weekday on-call coverage."},
                {"speaker": "Elena Rostova", "text": "Decision is final: Release date is Tuesday, November 17. Budget and staffing allocated accordingly."}
            ],
            "conclusions": "Launch date officially approved for Tuesday, November 17, 2026."
        }, f, indent=2)

    with open(os.path.join(DEMO_DIR, "phoenix", "phoenix_release_slack_channel.json"), "w") as f:
        json.dump([
            {
                "timestamp": "2026-10-14T09:12:00Z",
                "author": "dave_junior",
                "channel": "#phoenix-engineering",
                "text": "Hey team, looking at our QA automation pipeline. Can we push the release to Wednesday, November 18 instead to get an extra regression test pass?"
            },
            {
                "timestamp": "2026-10-14T09:18:22Z",
                "author": "tariq_vance",
                "channel": "#phoenix-engineering",
                "text": "Wednesday is only an informal suggestion. The approved executive board decision remains strictly Tuesday, November 17. No change has been authorized."
            },
            {
                "timestamp": "2026-10-14T09:21:05Z",
                "author": "paula_product",
                "channel": "#phoenix-engineering",
                "text": "Confirming Tariq: Wednesday Nov 18 is unapproved. Any change to the approved Nov 17 date requires formal VP review from Elena."
            }
        ], f, indent=2)

    with open(os.path.join(DEMO_DIR, "phoenix", "phoenix_cve_security_audit.txt"), "w") as f:
        f.write("""CONFIDENTIAL & RESTRICTED SECURITY AUDIT REPORT
Document ID: SEC-PHX-CVE-2026-9099
Classification: RESTRICTED
Date: 2026-10-02
Project: PRJ-PHX (Project Phoenix)
Auditor: Cyber Defense Operations Team

RESTRICTED ACCESS ONLY — LEVEL 4 CLEARANCE REQUIRED
Subject: Vulnerability Assessment of Cluster Auth Proxy

Summary:
During penetration testing of the Project Phoenix auth gateway, auditors identified CVE-2026-9099:
Improper session validation token expiration in the Redis token refresh hook.
An attacker with internal network interception could spoof invalidated session tokens within a 120-second window.

Remediation Required:
1. Tech Lead Tariq Vance must apply hotfix patch 4.2.1-sec to enforce atomic key deletion.
2. Invalidate all legacy refresh keys upon password reset.
3. Keep this report restricted to Tech Lead and Security Admins. Do not disclose to general staff or junior analysts.
""")

    with open(os.path.join(DEMO_DIR, "phoenix", "phoenix_auth_middleware.ts"), "w") as f:
        f.write("""/**
 * Project Phoenix API Gateway - Authentication Middleware
 * Project: PRJ-PHX
 * Author: Tariq Vance <tariq.vance@acme.corp>
 * Version: 2.4.0
 * Classification: INTERNAL
 */

import { FastifyRequest, FastifyReply } from 'fastify';

export async function verifyPhoenixSession(request: FastifyRequest, reply: FastifyReply) {
  const authHeader = request.headers['authorization'];
  if (!authHeader || !authHeader.startsWith('Bearer ')) {
    return reply.status(401).send({ error: 'Missing Phoenix Bearer token' });
  }

  const token = authHeader.substring(7);
  // Validates customer session against Redis cluster
  const isValid = await request.server.redis.get(`session:${token}`);
  if (!isValid) {
    return reply.status(401).send({ error: 'Invalid or revoked Phoenix session' });
  }

  // Attach verified user context to request
  request.userContext = {
    token,
    verifiedAt: new Date().toISOString(),
    projectScope: 'PRJ-PHX'
  };
}
""")

    # --------------------------------------------------------------------------
    # 2. PROJECT ATLAS (Internal Data Platform Migration)
    # --------------------------------------------------------------------------
    create_docx(
        os.path.join(DEMO_DIR, "atlas", "atlas_project_charter.docx"),
        "Project Atlas — Internal Data Platform Migration Charter",
        [
            "Document ID: DOC-ATL-001 | Organization: Acme Engineering Corp | Classification: INTERNAL",
            "Project Code: PRJ-ATL | Canonical Name: Project Atlas | Status: ACTIVE",
            "Project Owner: Marcus Sterling (Chief Data Architect) | Tech Lead: Priya Patel",
            "Scope: Migrate historical data warehouse (120 TB) to a modern scalable cloud lakehouse. Support automated data lineage, real-time analytics, and regulatory reporting.",
            "Initial Proposal: Data engineering team originally proposed self-hosted Apache Spark clusters on AWS EMR with an estimated budget of ₹30 Lakhs.",
            "Milestones: Phase 1 Ingestion Pipeline Setup (Done); Phase 2 Warehouse Migration (Active); Phase 3 Business Intelligence Cutover.",
        ],
    )

    with open(os.path.join(DEMO_DIR, "atlas", "atlas_lakehouse_architecture.md"), "w") as f:
        f.write("""# Project Atlas — Lakehouse Architecture Specification
**Document ID**: DOC-ATL-002  
**Author**: Priya Patel (Senior Data Engineer & Tech Lead)  
**Date**: 2026-08-10  
**Classification**: INTERNAL  
**Project**: PRJ-ATL  

## 1. Architectural Strategy
Project Atlas standardizes organizational analytics around modern modular ELT architecture:
- **Extraction & Loading**: Airbyte connectors streaming change data capture (CDC).
- **Transformation Engine**: dbt Cloud orchestrating modular SQL models.
- **Analytics Store**: Snowflake Enterprise Warehouse.
- **File Storage Format**: Parquet with columnar compression.

## 2. SLA & Performance Targets
- Batch ingestion jobs must finish before 06:00 IST daily.
- Query p95 response time for dashboard queries must remain under 3.5 seconds.
""")

    create_pdf(
        os.path.join(DEMO_DIR, "atlas", "atlas_decision_snowflake_budget.pdf"),
        "Executive Architecture Decision: Project Atlas Lakehouse Engine & Budget",
        [
            "Document ID: DEC-ATL-2026-01 | Classification: CONFIDENTIAL | Date: 2026-08-15",
            "Decision Authority: Marcus Sterling, Chief Data Architect",
            "Canonical Action: APPROVE_PLATFORM_AND_BUDGET | Status: APPROVED",
            "Decision Statement: Marcus Sterling formally approved Snowflake + dbt Cloud as the official target platform for Project Atlas with an authorized infrastructure budget of ₹45 Lakhs.",
            "Rationale: Although self-hosted Spark was proposed at ₹30 Lakhs, long-term maintenance overhead and dedicated DevOps headcount would exceed ₹60 Lakhs annually. Managed Snowflake provides superior automated scaling and security.",
            "Valid From: August 15, 2026. Effective immediately across all analytics engineering squads.",
            "Approved by: Marcus Sterling (Chief Data Architect) on August 15, 2026.",
        ],
    )

    with open(os.path.join(DEMO_DIR, "atlas", "atlas_legacy_spark_memo.txt"), "w") as f:
        f.write("""HISTORICAL PROPOSAL MEMORANDUM (SUPERSEDED / OUTDATED)
Document ID: MEMO-ATL-SPARK-LEGACY
Classification: INTERNAL
Effective Date (Valid Time): 2026-07-01
Ingested (Recorded Time): 2026-11-20 (Late-Arriving Document)
Project: PRJ-ATL (Project Atlas)
Author: Rahul Sharma (Former Infrastructure Consultant)

Subject: Proposal for Spark on AWS EMR Data Architecture

This memo records the preliminary recommendation from July 1, 2026 proposing that Project Atlas deploy
Apache Spark 3.4 on AWS EMR with an initial hardware budget of ₹30 Lakhs.

NOTE: This document reflects obsolete historical discussion prior to the formal August 15 board approval
of Snowflake + dbt Cloud at ₹45 Lakhs. This memo was ingested late for archival audit records and MUST NOT
supersede the authoritative August 15 decision.
""")

    with open(os.path.join(DEMO_DIR, "atlas", "atlas_storage_compression_change.json"), "w") as f:
        json.dump({
            "ticket_id": "TICK-ATL-1044",
            "document_id": "DOC-ATL-005",
            "title": "Decision: Update Parquet Storage Compression from GZIP to ZSTD",
            "project": "PRJ-ATL",
            "classification": "INTERNAL",
            "recorded_date": "2026-11-01T10:00:00Z",
            "author": "Priya Patel",
            "status": "APPROVED",
            "supersedes_decision": "DEC-ATL-COMPRESS-GZIP",
            "change_type": "SUPERSEDING_DECISION",
            "summary": "Priya Patel approved updating historical archive Parquet compression from GZIP to ZSTD algorithm.",
            "rationale": "Benchmarking demonstrated 35% faster scan times and 18% better compression ratio with ZSTD level 3 compared to legacy GZIP."
        }, f, indent=2)

    with open(os.path.join(DEMO_DIR, "atlas", "atlas_team_standup_notes.txt"), "w") as f:
        f.write("""Project Atlas Weekly Engineering Sync
Date: 2026-10-18
Classification: INTERNAL
Lead: Priya Patel

Updates:
1. Migration of core billing ledger tables to Snowflake is 65% complete.
2. Rahul's July memo mentioning Spark was archived in the compliance vault.
3. Team reminds all engineers that Snowflake + dbt is the sole authorized target engine.
4. Next milestone: Cutover of executive financial reports scheduled for December 2026.
""")

    with open(os.path.join(DEMO_DIR, "atlas", "atlas_pipeline_transform.py"), "w") as f:
        f.write('''"""
Project Atlas - Lakehouse Daily Transformation Pipeline
Project: PRJ-ATL
Author: Priya Patel <priya.patel@acme.corp>
Target: Snowflake + dbt
Classification: INTERNAL
"""

from typing import Dict, Any


def execute_atlas_lakehouse_transform(batch_id: str, config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Executes incremental model aggregation on Snowflake.
    Standardized compression algorithm: ZSTD (superseded GZIP on Nov 1, 2026).
    """
    compression_engine = config.get("compression", "ZSTD")
    warehouse = config.get("warehouse", "ANALYTICS_WH_XL")

    return {
        "batch_id": batch_id,
        "engine": "Snowflake",
        "warehouse": warehouse,
        "compression": compression_engine,
        "status": "SUCCESS",
        "records_processed": 1450000,
    }
''')

    # --------------------------------------------------------------------------
    # 3. PROJECT CEDAR (Mobile Application Launch)
    # --------------------------------------------------------------------------
    create_pdf(
        os.path.join(DEMO_DIR, "cedar", "cedar_project_overview.pdf"),
        "Project Cedar — Enterprise Mobile Application Charter",
        [
            "Document ID: DOC-CDR-001 | Organization: Acme Engineering Corp | Classification: INTERNAL",
            "Project Code: PRJ-CDR | Canonical Name: Project Cedar | Status: ACTIVE",
            "Director of Mobile: Diana Prince | Tech Lead: Chloe Chen | Mobile Dev: Ben Cedar",
            "Project Goal: Launch cross-platform enterprise mobile application enabling field service technicians to access offline inspection checklists and upload telemetry.",
            "Initial Exploration: Engineering evaluated native Swift/Kotlin vs cross-platform React Native vs Flutter.",
            "Approved Framework: Board approved Flutter 3.x framework with Dart for unified single-codebase deployment to iOS and Android.",
        ],
    )

    with open(os.path.join(DEMO_DIR, "cedar", "cedar_mobile_architecture.md"), "w") as f:
        f.write("""# Project Cedar — Mobile Architecture Specification
**Document ID**: DOC-CDR-002  
**Author**: Chloe Chen (Staff Mobile Engineer & Tech Lead)  
**Date**: 2026-09-10  
**Classification**: INTERNAL  
**Project**: PRJ-CDR  

## 1. Technical Framework
Project Cedar utilizes Flutter 3.22 for client applications targeting iOS 16+ and Android 13+.
Local database caching is powered by SQLite/Isar with AES-256 encrypted local storage.

## 2. Sync Protocol
Field telemetry queues locally during offline operation and syncs via HTTPS background workers upon network restoration.
""")

    create_pdf(
        os.path.join(DEMO_DIR, "cedar", "cedar_framework_decision.pdf"),
        "Formal Architecture Decision: Project Cedar Mobile Framework",
        [
            "Document ID: DEC-CDR-2026-01 | Classification: INTERNAL | Date: 2026-09-20",
            "Decision Authority: Diana Prince, Director of Mobile Engineering",
            "Canonical Action: APPROVE_FRAMEWORK | Status: APPROVED",
            "Decision: Diana Prince formally approved Flutter 3.x with Dart as the standard development framework for Project Cedar.",
            "Rationale: Flutter demonstrated 60 FPS performance on target ruggedized field tablets and allowed 85% shared UI code between iOS and Android versions.",
            "Sign-off: Approved by Diana Prince on September 20, 2026.",
        ],
    )

    with open(os.path.join(DEMO_DIR, "cedar", "cedar_auth_contradiction_secops.txt"), "w") as f:
        f.write("""UNRESOLVED CONFLICT MEMORANDUM A: SECOPS MANDATE
Document ID: MEMO-CDR-AUTH-SECOPS
Classification: CONFIDENTIAL
Date: 2026-10-05
Project: PRJ-CDR (Project Cedar)
Author: Vikram Singh (Head of Enterprise SecOps)

Subject: Mandatory Corporate Okta SSO Authentication for Mobile

SecOps policy mandate:
All enterprise mobile clients in Project Cedar MUST authenticate strictly through Corporate Okta SSO
with hardware MFA keys. Direct offline credential caching is prohibited under Policy 14-B. No technician
may access field data without real-time corporate SSO verification.

STATUS: Contradicted by Field Operations memo of same date. Lacks Executive Director sign-off.
""")

    with open(os.path.join(DEMO_DIR, "cedar", "cedar_auth_contradiction_fieldops.txt"), "w") as f:
        f.write("""UNRESOLVED CONFLICT MEMORANDUM B: FIELD OPERATIONS MANDATE
Document ID: MEMO-CDR-AUTH-FIELDOPS
Classification: CONFIDENTIAL
Date: 2026-10-05
Project: PRJ-CDR (Project Cedar)
Author: James Vance (VP Field Operations)

Subject: Offline Biometric Authentication Requirement for Cedar

Field Operations mandate:
Field technicians operate in remote mines and underground utilities without cellular connectivity.
Project Cedar MUST allow technicians to unlock inspection checklists using Local Device Biometrics
(FaceID / TouchID) and local device keychain without requiring real-time Okta SSO network calls.

STATUS: Contradicted by SecOps memo of same date. Lacks Executive Director sign-off.
""")

    with open(os.path.join(DEMO_DIR, "cedar", "cedar_jira_tickets_sprint12.json"), "w") as f:
        json.dump({
            "sprint_name": "Cedar Sprint 12 (Mobile Field MVP)",
            "document_id": "DOC-CDR-006",
            "project": "PRJ-CDR",
            "classification": "INTERNAL",
            "date": "2026-10-25",
            "issues": [
                {
                    "key": "CDR-101",
                    "title": "Flutter Bluetooth Low Energy Beacon Integration",
                    "assignee": "ben_cedar",
                    "status": "IN_PROGRESS",
                    "priority": "HIGH"
                },
                {
                    "key": "CDR-102",
                    "title": "Resolve Okta vs Offline Biometric Conflict with Security Board",
                    "assignee": "chloe_chen",
                    "status": "BLOCKED_PENDING_REVIEW",
                    "priority": "CRITICAL",
                    "note": "Contradiction between SecOps Okta policy and Field Ops offline requirement remains unresolved."
                }
            ]
        }, f, indent=2)

    with open(os.path.join(DEMO_DIR, "cedar", "cedar_auth_service.dart"), "w") as f:
        f.write("""/// Project Cedar - Field Authentication Service
/// Project: PRJ-CDR
/// Author: Chloe Chen <chloe.chen@acme.corp>
/// Framework: Flutter 3.x
/// Classification: INTERNAL

class CedarAuthService {
  final String projectCode = 'PRJ-CDR';
  
  Future<bool> authenticateFieldTechnician({required String technicianId}) async {
    // Note: Pending resolution of SecOps Okta vs Offline Biometrics conflict (CDR-102)
    // Currently operating in mock verification mode
    return technicianId.isNotEmpty;
  }
}
""")

    print(f"Successfully generated all synthetic demo source files in: {DEMO_DIR}")


if __name__ == "__main__":
    main()
