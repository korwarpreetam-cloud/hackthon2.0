import pytest
from backend.app.models.document import Document
from backend.app.models.knowledge_store import (
    KnowledgeRecord,
    KnowledgeRelationship,
    KnowledgeDecision,
    KnowledgeConflict,
)
from backend.app.knowledge_store.enums import (
    KnowledgeRecordType,
    KnowledgeLifecycleStatus,
    GraphRelationshipType,
)
from backend.app.intelligence.intelligence_service import IntelligenceService
from backend.app.intelligence.enums import ImpactCategory, DiscoveryCategory


def test_impact_analysis_bounded_traversal(db_session):
    """Test impact analysis traverses outward graph edges and classifies impact categories with explainable paths."""
    doc = Document(
        id="doc-impact-1",
        source_type="TXT",
        source_id="src-imp1",
        title="Impact Doc",
        original_filename="imp.txt",
        file_size=100,
        content_hash="h_imp1",
        raw_text="Migration text",
        cleaned_text="Migration text",
        processing_status="COMPLETED",
    )
    db_session.add(doc)

    # Root record: Database Migration
    root = KnowledgeRecord(
        id="root-db-rec",
        record_type=KnowledgeRecordType.DECISION.value,
        canonical_identifier="dec-db-mig",
        title="PostgreSQL Migration",
        description="Migrate DB to PostgreSQL.",
        source_document_id=doc.id,
    )
    # Target 1: Auth Service (Direct Impact)
    auth_srv = KnowledgeRecord(
        id="target-auth-rec",
        record_type=KnowledgeRecordType.CLAIM.value,
        canonical_identifier="claim-auth",
        title="Auth Service Schema",
        description="Auth service schema depends on DB.",
        source_document_id=doc.id,
    )
    # Target 2: Payment Service (Indirect Impact via Auth)
    pay_srv = KnowledgeRecord(
        id="target-pay-rec",
        record_type=KnowledgeRecordType.CLAIM.value,
        canonical_identifier="claim-pay",
        title="Payment Service Gateway",
        description="Payments depend on Auth.",
        source_document_id=doc.id,
    )
    db_session.add_all([root, auth_srv, pay_srv])
    db_session.flush()

    # Edge 1: Root -> Auth
    e1 = KnowledgeRelationship(
        id="e-imp-1",
        source_record_id=root.id,
        source_node_type=root.record_type,
        target_record_id=auth_srv.id,
        target_node_type=auth_srv.record_type,
        relationship_type=GraphRelationshipType.ENTITY_DEPENDS_ON_ENTITY.value,
        confidence=1.0,
    )
    # Edge 2: Auth -> Payments
    e2 = KnowledgeRelationship(
        id="e-imp-2",
        source_record_id=auth_srv.id,
        source_node_type=auth_srv.record_type,
        target_record_id=pay_srv.id,
        target_node_type=pay_srv.record_type,
        relationship_type=GraphRelationshipType.ENTITY_DEPENDS_ON_ENTITY.value,
        confidence=0.9,
    )
    db_session.add_all([e1, e2])
    db_session.commit()

    service = IntelligenceService(db_session)
    resp = service.impact_service.analyze_impact(root.id, max_depth=2)

    assert resp.root_entity_id == root.id
    assert len(resp.impact_items) == 2

    # Check path and categories
    item1 = next(i for i in resp.impact_items if i.affected_record_id == auth_srv.id)
    assert item1.impact_category == ImpactCategory.DEPENDENCY_IMPACT
    assert "ENTITY_DEPENDS_ON_ENTITY" in " ".join(item1.relationship_path)

    item2 = next(i for i in resp.impact_items if i.affected_record_id == pay_srv.id)
    assert item2.impact_category == ImpactCategory.DEPENDENCY_IMPACT


def test_knowledge_discovery_identifies_conflicts_and_unverified_approvals(db_session):
    """Test knowledge discovery detects active policy contradictions and unverified approver authorities."""
    doc = Document(
        id="doc-disc-1",
        source_type="TXT",
        source_id="src-disc1",
        title="Discovery Doc",
        original_filename="disc.txt",
        file_size=100,
        content_hash="h_disc1",
        raw_text="Discovery text",
        cleaned_text="Discovery text",
        processing_status="COMPLETED",
    )
    db_session.add(doc)

    r1 = KnowledgeRecord(
        id="rec-claim-a",
        record_type=KnowledgeRecordType.CLAIM.value,
        canonical_identifier="c-a",
        title="Policy A",
        description="Policy A",
        source_document_id=doc.id,
    )
    r2 = KnowledgeRecord(
        id="rec-claim-b",
        record_type=KnowledgeRecordType.CLAIM.value,
        canonical_identifier="c-b",
        title="Policy B",
        description="Policy B",
        source_document_id=doc.id,
    )
    db_session.add_all([r1, r2])
    db_session.flush()

    # Active conflict
    conf = KnowledgeConflict(
        id="conf-1",
        primary_record_id=r1.id,
        conflicting_record_id=r2.id,
        conflict_category="POLICY_CONTRADICTION",
        is_genuine_contradiction=True,
    )
    # Decision with unverified authority
    r_dec = KnowledgeRecord(
        id="rec-dec-unver",
        record_type=KnowledgeRecordType.DECISION.value,
        canonical_identifier="dec-unver",
        title="Unverified Decision",
        description="Decision without policy authority check",
        source_document_id=doc.id,
    )
    db_session.add(r_dec)
    db_session.flush()

    dec = KnowledgeDecision(
        knowledge_record_id=r_dec.id,
        canonical_decision_id="dec-unver",
        decision_action="APPROVE",
        stated_status="APPROVED_AS_STATED",
        authority_status="APPROVER_AUTHORITY_UNVERIFIED",
        approver_canonical_id="EMP999",
        cycle_detected=False,
    )
    db_session.add_all([conf, dec])
    db_session.commit()

    service = IntelligenceService(db_session)
    resp = service.discovery_service.discover_insights()

    assert resp.total_discoveries >= 2
    cats = [d.category for d in resp.discovery_items]
    assert DiscoveryCategory.CONTRADICTORY_POLICY in cats
    assert DiscoveryCategory.UNRESOLVED_DECISION in cats
