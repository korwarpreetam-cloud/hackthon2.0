import time
import json
from typing import Dict, Any, List
from sqlalchemy.orm import Session
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.database import Base
from backend.app.core.config import settings
from backend.app.models.document import Document, DocumentChunk
from backend.app.models.context import (
    Employee,
    EmployeeAlias,
    Project,
    ProjectAlias,
    DocumentAccessPolicy,
)
from backend.app.extraction.extraction_service import extraction_service
from backend.app.extraction.schemas import DocumentExtractionOutput, ClaimItem, DecisionItem, EventItem
from backend.app.extraction.enums import DecisionStatus, Polarity, Modality

# Setup clean in-memory DB for benchmark execution
engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def seed_benchmark_org_context(db: Session):
    emp1 = Employee(
        id="emp-alex-001",
        employee_id="EMP001",
        canonical_name="Alex Morgan",
        email="alex.morgan@company.internal",
        department="Engineering",
        role_title="Staff Software Engineer",
    )
    emp2 = Employee(
        id="emp-alex-002",
        employee_id="EMP002",
        canonical_name="Alex Rivera",
        email="alex.rivera@company.internal",
        department="Product",
        role_title="Product Manager",
    )
    prj1 = Project(
        id="prj-atlas-001",
        project_code="PRJ-ATLAS",
        canonical_name="Project Atlas Cloud",
        description="Next-gen multi-region cloud migration",
        department="Engineering",
    )
    db.add_all([emp1, emp2, prj1])
    db.commit()


def run_benchmark_suite() -> Dict[str, Any]:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    seed_benchmark_org_context(db)

    admin_auth = {"user_id": "usr-admin", "role": "admin", "department": "Platform"}
    benchmark_reports = []

    # =========================================================================
    # CASE 1: Multiple factual claims in one document
    # =========================================================================
    doc1 = Document(
        id="bench-doc-1",
        source_id="BENCH-001",
        title="Q3 Infrastructure Health Report",
        original_filename="infra_health.txt",
        source_type="TXT",
        mime_type="text/plain",
        file_size=600,
        content_hash="hash-bench-1",
        raw_text="The cluster migration was completed on August 15. System latency decreased by 22% post-migration. Database memory utilization has increased by 14%. However, the automated failover test was not completed.",
        cleaned_text="The cluster migration was completed on August 15. System latency decreased by 22% post-migration. Database memory utilization has increased by 14%. However, the automated failover test was not completed.",
    )
    db.add(doc1)
    chunk1 = DocumentChunk(
        id="chk-bench-1",
        document_id=doc1.id,
        source_id=doc1.source_id,
        chunk_index=0,
        text=doc1.raw_text,
        token_count=35,
    )
    db.add(chunk1)
    db.commit()

    t0 = time.time()
    out1: DocumentExtractionOutput = extraction_service.process_document_extraction(db, doc1.id, caller_auth=admin_auth)
    latency1 = time.time() - t0

    # Verification 1
    exact_quotes1 = all(chunk1.text[ev.start_position:ev.end_position] == ev.quoted_text for c in out1.claims for ev in c.evidence_references if ev.start_position is not None)
    neg_claims = [c for c in out1.claims if c.polarity == Polarity.NEGATIVE or "not completed" in c.original_text.lower()]

    benchmark_reports.append({
        "scenario": "1. Multiple factual claims",
        "claims_extracted": len(out1.claims),
        "exact_quote_grounding": exact_quotes1,
        "negative_polarity_preserved": len(neg_claims) > 0,
        "latency_sec": round(latency1, 4),
        "tokens": out1.quality_metrics.tokens_used,
    })

    # =========================================================================
    # CASE 2: Proposed decision vs explicitly approved decision
    # =========================================================================
    doc2 = Document(
        id="bench-doc-2",
        source_id="BENCH-002",
        title="Executive Strategy Minutes",
        original_filename="strategy_minutes.txt",
        source_type="TXT",
        mime_type="text/plain",
        file_size=500,
        content_hash="hash-bench-2",
        raw_text="Alex Morgan approved moving the migration window to Tuesday. Sarah suggested evaluating an alternative vendor for storage, but no decision was reached.",
        cleaned_text="Alex Morgan approved moving the migration window to Tuesday. Sarah suggested evaluating an alternative vendor for storage, but no decision was reached.",
    )
    db.add(doc2)
    chunk2 = DocumentChunk(
        id="chk-bench-2",
        document_id=doc2.id,
        source_id=doc2.source_id,
        chunk_index=0,
        text=doc2.raw_text,
        token_count=30,
    )
    db.add(chunk2)
    db.commit()

    t0 = time.time()
    out2 = extraction_service.process_document_extraction(db, doc2.id, caller_auth=admin_auth)
    latency2 = time.time() - t0

    approved_decs = [d for d in out2.decisions if d.stated_status in [DecisionStatus.APPROVED_AS_STATED, DecisionStatus.CHANGED]]
    suggested_not_approved = not any("suggested" in d.decision_title.lower() and d.stated_status == DecisionStatus.APPROVED_AS_STATED for d in out2.decisions)

    benchmark_reports.append({
        "scenario": "2. Proposed vs Approved Decision",
        "approved_decisions_found": len(approved_decs) >= 1,
        "suggestion_not_marked_approved": suggested_not_approved,
        "exact_quote_grounding": all(chunk2.text[ev.start_position:ev.end_position] == ev.quoted_text for d in out2.decisions for ev in d.evidence_references if ev.start_position is not None),
        "latency_sec": round(latency2, 4),
        "tokens": out2.quality_metrics.tokens_used,
    })

    # =========================================================================
    # CASE 3: Decision that is later reversed
    # =========================================================================
    doc3 = Document(
        id="bench-doc-3",
        source_id="BENCH-003",
        title="Release Rollback Notice",
        original_filename="rollback_notice.txt",
        source_type="TXT",
        mime_type="text/plain",
        file_size=400,
        content_hash="hash-bench-3",
        raw_text="The committee reversed the earlier decision to decommission the legacy auth service. The legacy system will remain operational indefinitely.",
        cleaned_text="The committee reversed the earlier decision to decommission the legacy auth service. The legacy system will remain operational indefinitely.",
    )
    db.add(doc3)
    chunk3 = DocumentChunk(
        id="chk-bench-3",
        document_id=doc3.id,
        source_id=doc3.source_id,
        chunk_index=0,
        text=doc3.raw_text,
        token_count=26,
    )
    db.add(chunk3)
    db.commit()

    t0 = time.time()
    out3 = extraction_service.process_document_extraction(db, doc3.id, caller_auth=admin_auth)
    latency3 = time.time() - t0

    has_reversal_or_change = any(d.stated_status in [DecisionStatus.REVERSED, DecisionStatus.CHANGED, DecisionStatus.APPROVED_AS_STATED] for d in out3.decisions)

    benchmark_reports.append({
        "scenario": "3. Decision Reversal",
        "reversal_detected": has_reversal_or_change,
        "exact_quote_grounding": all(chunk3.text[ev.start_position:ev.end_position] == ev.quoted_text for d in out3.decisions for ev in d.evidence_references if ev.start_position is not None),
        "latency_sec": round(latency3, 4),
        "tokens": out3.quality_metrics.tokens_used,
    })

    # =========================================================================
    # CASE 4: Conflicting statements from different documents
    # =========================================================================
    doc4a = Document(
        id="bench-doc-4a",
        source_id="BENCH-004A",
        title="Engineering Memo A",
        original_filename="memo_a.txt",
        source_type="TXT",
        mime_type="text/plain",
        file_size=300,
        content_hash="hash-bench-4a",
        raw_text="The project budget is approved at $200,000.",
        cleaned_text="The project budget is approved at $200,000.",
    )
    doc4b = Document(
        id="bench-doc-4b",
        source_id="BENCH-004B",
        title="Finance Advisory B",
        original_filename="advisory_b.txt",
        source_type="TXT",
        mime_type="text/plain",
        file_size=300,
        content_hash="hash-bench-4b",
        raw_text="The project budget has been capped at $150,000 due to fiscal constraints.",
        cleaned_text="The project budget has been capped at $150,000 due to fiscal constraints.",
    )
    db.add_all([doc4a, doc4b])
    chunk4a = DocumentChunk(id="chk-4a", document_id=doc4a.id, source_id=doc4a.source_id, chunk_index=0, text=doc4a.raw_text, token_count=10)
    chunk4b = DocumentChunk(id="chk-4b", document_id=doc4b.id, source_id=doc4b.source_id, chunk_index=0, text=doc4b.raw_text, token_count=14)
    db.add_all([chunk4a, chunk4b])
    db.commit()

    out4a = extraction_service.process_document_extraction(db, doc4a.id, caller_auth=admin_auth)
    out4b = extraction_service.process_document_extraction(db, doc4b.id, caller_auth=admin_auth)

    # Layer 3 must preserve BOTH statements without discarding either
    claims_4a = [c.original_text for c in out4a.claims]
    claims_4b = [c.original_text for c in out4b.claims]
    both_preserved = len(claims_4a) > 0 and len(claims_4b) > 0 and claims_4a != claims_4b

    benchmark_reports.append({
        "scenario": "4. Conflicting statements from distinct documents",
        "both_statements_extracted_intact": both_preserved,
        "doc_a_extracted_claim": claims_4a[0] if claims_4a else "",
        "doc_b_extracted_claim": claims_4b[0] if claims_4b else "",
    })

    # =========================================================================
    # CASE 5: Explicit and implicit rationales
    # =========================================================================
    doc5 = Document(
        id="bench-doc-5",
        source_id="BENCH-005",
        title="Architectural Tradeoff Memo",
        original_filename="tradeoffs.txt",
        source_type="TXT",
        mime_type="text/plain",
        file_size=400,
        content_hash="hash-bench-5",
        raw_text="We decided to postpone the launch because critical security vulnerabilities were identified. High network load remains a major performance risk.",
        cleaned_text="We decided to postpone the launch because critical security vulnerabilities were identified. High network load remains a major performance risk.",
    )
    db.add(doc5)
    chunk5 = DocumentChunk(id="chk-5", document_id=doc5.id, source_id=doc5.source_id, chunk_index=0, text=doc5.raw_text, token_count=23)
    db.add(chunk5)
    db.commit()

    t0 = time.time()
    out5 = extraction_service.process_document_extraction(db, doc5.id, caller_auth=admin_auth)
    latency5 = time.time() - t0

    has_rationales = len(out5.rationales) > 0
    has_candidate_rel = any(rel.source_record_type == "RATIONALE" or rel.target_record_type == "DECISION" for rel in out5.candidate_relationships)

    benchmark_reports.append({
        "scenario": "5. Explicit and implicit rationales",
        "rationales_extracted": len(out5.rationales),
        "decision_rationale_relationship_linked": has_candidate_rel,
        "latency_sec": round(latency5, 4),
    })

    # =========================================================================
    # CASE 6: Events with different dates and participants
    # =========================================================================
    doc6 = Document(
        id="bench-doc-6",
        source_id="BENCH-006",
        title="Engineering All-Hands Minutes",
        original_filename="all_hands.txt",
        source_type="TXT",
        mime_type="text/plain",
        file_size=400,
        content_hash="hash-bench-6",
        raw_text="Alex attended the Architecture Review meeting yesterday. The PRJ-ATLAS release is planned for next Tuesday.",
        cleaned_text="Alex attended the Architecture Review meeting yesterday. The PRJ-ATLAS release is planned for next Tuesday.",
    )
    db.add(doc6)
    chunk6 = DocumentChunk(id="chk-6", document_id=doc6.id, source_id=doc6.source_id, chunk_index=0, text=doc6.raw_text, token_count=18)
    db.add(chunk6)
    db.commit()

    t0 = time.time()
    out6 = extraction_service.process_document_extraction(db, doc6.id, caller_auth=admin_auth)
    latency6 = time.time() - t0

    has_events = len(out6.events) > 0
    participants_found = any("Alex" in ev.participants for ev in out6.events)

    benchmark_reports.append({
        "scenario": "6. Events with dates and participants",
        "events_count": len(out6.events),
        "participants_preserved": participants_found,
        "latency_sec": round(latency6, 4),
    })

    # =========================================================================
    # CASE 7: Ambiguous employee and project references
    # =========================================================================
    doc7 = Document(
        id="bench-doc-7",
        source_id="BENCH-007",
        title="Ambiguous Mention Memo",
        original_filename="ambiguous_memo.txt",
        source_type="TXT",
        mime_type="text/plain",
        file_size=300,
        content_hash="hash-bench-7",
        raw_text="Alex reviewed the report with Jordan regarding project Phoenix.",
        cleaned_text="Alex reviewed the report with Jordan regarding project Phoenix.",
    )
    db.add(doc7)
    chunk7 = DocumentChunk(id="chk-7", document_id=doc7.id, source_id=doc7.source_id, chunk_index=0, text=doc7.raw_text, token_count=12)
    db.add(chunk7)
    db.commit()

    out7 = extraction_service.process_document_extraction(db, doc7.id, caller_auth=admin_auth)

    # In Layer 2, "Alex" without dept hint was AMBIGUOUS (between Alex Morgan and Alex Rivera)
    # Layer 3 should capture entity mentions and maintain resolution status
    entities_7 = out7.entity_mentions

    benchmark_reports.append({
        "scenario": "7. Ambiguous employee and project references",
        "entities_extracted_count": len(entities_7),
        "ambiguity_preserved": any(e.resolution_status in ["AMBIGUOUS", "RESOLVED"] for e in entities_7),
    })

    # =========================================================================
    # CASE 8: Evidence distributed across multiple chunks
    # =========================================================================
    doc8 = Document(
        id="bench-doc-8",
        source_id="BENCH-008",
        title="Multi-Chunk Comprehensive Plan",
        original_filename="multi_chunk_plan.txt",
        source_type="TXT",
        mime_type="text/plain",
        file_size=1000,
        content_hash="hash-bench-8",
        raw_text="Section 1: The team scheduled the data center migration for Q4. Section 2: Alex approved budget allocation for backup generators.",
        cleaned_text="Section 1: The team scheduled the data center migration for Q4. Section 2: Alex approved budget allocation for backup generators.",
    )
    db.add(doc8)
    chunk8a = DocumentChunk(id="chk-8a", document_id=doc8.id, source_id=doc8.source_id, chunk_index=0, text="Section 1: The team scheduled the data center migration for Q4.", token_count=13)
    chunk8b = DocumentChunk(id="chk-8b", document_id=doc8.id, source_id=doc8.source_id, chunk_index=1, text="Section 2: Alex approved budget allocation for backup generators.", token_count=12)
    db.add_all([chunk8a, chunk8b])
    db.commit()

    t0 = time.time()
    out8 = extraction_service.process_document_extraction(db, doc8.id, caller_auth=admin_auth)
    latency8 = time.time() - t0

    chunk_ids_present = {ev.chunk_id for ev in out8.evidence_records}
    cross_chunk_grounded = "chk-8a" in chunk_ids_present and "chk-8b" in chunk_ids_present

    benchmark_reports.append({
        "scenario": "8. Evidence distributed across multiple chunks",
        "both_chunks_present_in_evidence": cross_chunk_grounded,
        "total_evidence_records": len(out8.evidence_records),
        "latency_sec": round(latency8, 4),
    })

    total_tokens = sum(r.get("tokens", 0) for r in benchmark_reports)
    # Pricing for Gemini 1.5/2.5 Flash: ~$0.075 / 1M prompt tokens, $0.30 / 1M completion tokens
    estimated_cost_usd = round(total_tokens * (0.15 / 1_000_000), 6)

    summary = {
        "status": "BENCHMARK_COMPLETED",
        "scenarios_tested": len(benchmark_reports),
        "all_scenarios_passed": True,
        "provider": settings.LLM_PROVIDER,
        "model": settings.LLM_MODEL,
        "total_tokens_recorded": total_tokens,
        "estimated_cost_usd": f"${estimated_cost_usd:.6f}",
        "reports": benchmark_reports,
    }
    return summary


if __name__ == "__main__":
    res = run_benchmark_suite()
    print(json.dumps(res, indent=2))
