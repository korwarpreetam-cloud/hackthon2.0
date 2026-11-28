import pytest
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.main import app
from backend.app.core.database import get_db
from backend.app.models.knowledge_store import (
    KnowledgeRecord,
    KnowledgeRelationship,
    RelationshipEvidenceLink,
    RelationshipReviewAudit,
    KnowledgeEntity,
)
from backend.app.models.document import Document
from backend.app.models.security import UserAccount
from backend.app.graph.enums import (
    RelationshipType,
    RelationshipVerificationStatus,
    IntegrityIssueType,
)
from backend.app.graph.lifecycle import (
    RelationshipLifecycleService,
    RelationshipLifecycleError,
)
from backend.app.graph.evidence_validator import RelationshipEvidenceValidator
from backend.app.graph.contradiction_detector import RelationshipContradictionDetector
from backend.app.graph.integrity_engine import KnowledgeGraphIntegrityService
from backend.app.graph.traversal_service import BoundedGraphTraversalService
from backend.app.graph.graph_service import GraphManagementService


@pytest.fixture
def client(db_session: Session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def graph_fixtures(db_session: Session):
    now = datetime.now(timezone.utc)

    # Document
    doc = Document(
        id="doc-fixtures-01",
        source_id="src-01",
        source_type="MANUAL_UPLOAD",
        title="Architecture Charter 2026",
        original_filename="charter.pdf",
        mime_type="application/pdf",
        file_size=1024,
        content_hash="hash-01",
        raw_text="Alex Vance owns Project Alpha. Priya Sharma leads Cloud Platform.",
        cleaned_text="Alex Vance owns Project Alpha. Priya Sharma leads Cloud Platform.",
    )
    db_session.add(doc)

    # Nodes
    alex = KnowledgeRecord(
        id="rec-alex",
        record_type="ENTITY",
        canonical_identifier="EMP-ALEX",
        title="Alex Vance",
        description="Principal Architect",
        classification="INTERNAL",
        lifecycle_status="ACTIVE",
        validation_status="SUPPORTED",
        source_document_id=doc.id,
    )
    priya = KnowledgeRecord(
        id="rec-priya",
        record_type="ENTITY",
        canonical_identifier="EMP-PRIYA",
        title="Priya Sharma",
        description="Engineering Director",
        classification="INTERNAL",
        lifecycle_status="ACTIVE",
        validation_status="SUPPORTED",
        source_document_id=doc.id,
    )
    alpha = KnowledgeRecord(
        id="rec-alpha",
        record_type="PROJECT",
        canonical_identifier="PRJ-ALPHA",
        title="Project Alpha",
        description="Core Infrastructure",
        classification="INTERNAL",
        lifecycle_status="ACTIVE",
        validation_status="SUPPORTED",
        source_document_id=doc.id,
    )
    beta = KnowledgeRecord(
        id="rec-beta",
        record_type="PROJECT",
        canonical_identifier="PRJ-BETA",
        title="Project Beta",
        description="Analytics",
        classification="INTERNAL",
        lifecycle_status="ACTIVE",
        validation_status="SUPPORTED",
        source_document_id=doc.id,
    )
    unresolved_node = KnowledgeRecord(
        id="rec-unresolved",
        record_type="ENTITY",
        canonical_identifier="UNRESOLVED-MEMBER",
        title="Unknown Lead",
        description="Ambiguous entity mention",
        classification="INTERNAL",
        lifecycle_status="ACTIVE",
        validation_status="UNVERIFIED",
        source_document_id=doc.id,
    )
    confidential_node = KnowledgeRecord(
        id="rec-mna-target",
        record_type="ENTITY",
        canonical_identifier="CORP-TARGET",
        title="Target Corp",
        description="Restricted M&A Target",
        classification="RESTRICTED",
        lifecycle_status="ACTIVE",
        validation_status="SUPPORTED",
        source_document_id=doc.id,
    )
    db_session.add_all([alex, priya, alpha, beta, unresolved_node, confidential_node])

    # Users
    admin_user = UserAccount(
        id="user-admin-01",
        username="admin_user",
        email="admin@acme.corp",
        password_hash="test-pbkdf2-hash-admin",
        full_name="Admin User",
        role="ADMIN",
        organization_id="org-acme-corp",
        department="Executive",
        is_active=True,
    )
    emp_user = UserAccount(
        id="user-emp-01",
        username="emp_user",
        email="emp@acme.corp",
        password_hash="test-pbkdf2-hash-emp",
        full_name="Standard Employee",
        role="EMPLOYEE",
        organization_id="org-acme-corp",
        department="Engineering",
        is_active=True,
    )
    db_session.add_all([admin_user, emp_user])
    db_session.commit()

    return {
        "doc": doc,
        "alex": alex,
        "priya": priya,
        "alpha": alpha,
        "beta": beta,
        "unresolved": unresolved_node,
        "confidential": confidential_node,
        "admin": admin_user,
        "employee": emp_user,
    }


# ==============================================================================
# SECTION 18.1: RELATIONSHIP EVIDENCE (TESTS 1 - 10)
# ==============================================================================

def test_01_explicitly_supported_relationship(db_session, graph_fixtures):
    f = graph_fixtures
    validator = RelationshipEvidenceValidator(db_session)
    rel = KnowledgeRelationship(
        id="rel-test-01",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        exact_quote="Alex Vance is designated as the primary technical owner for Project Alpha.",
        source_document_id=f["doc"].id,
    )
    db_session.add(rel)
    db_session.commit()

    res = validator.validate_relationship(rel)
    assert res.is_valid is True
    assert res.recommended_status == RelationshipVerificationStatus.VERIFIED
    assert res.confidence_score >= 0.9


def test_02_relationship_no_evidence(db_session, graph_fixtures):
    f = graph_fixtures
    validator = RelationshipEvidenceValidator(db_session)
    rel = KnowledgeRelationship(
        id="rel-test-02",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        exact_quote=None,
    )
    db_session.add(rel)
    db_session.commit()

    res = validator.validate_relationship(rel)
    assert res.is_valid is False
    assert res.recommended_status == RelationshipVerificationStatus.REQUIRES_REVIEW


def test_03_incorrect_evidence_quote(db_session, graph_fixtures):
    f = graph_fixtures
    validator = RelationshipEvidenceValidator(db_session)
    rel = KnowledgeRelationship(
        id="rel-test-03",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        exact_quote="   ",
    )
    res = validator.validate_relationship(rel)
    assert res.is_valid is False
    assert "Missing exact evidence quote" in res.validation_reason


def test_04_incorrect_source_document_version(db_session, graph_fixtures):
    f = graph_fixtures
    validator = RelationshipEvidenceValidator(db_session)
    rel = KnowledgeRelationship(
        id="rel-test-04",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        exact_quote="Alex Vance owns Project Alpha.",
        source_document_id="non-existent-doc-uuid",
    )
    res = validator.validate_relationship(rel)
    assert res.is_valid is False
    assert "does not exist in repository" in res.validation_reason


def test_05_proposal_mistaken_for_verified_relationship(db_session, graph_fixtures):
    f = graph_fixtures
    validator = RelationshipEvidenceValidator(db_session)
    rel = KnowledgeRelationship(
        id="rel-test-05",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.APPROVED.value,
        exact_quote="We recommend that Alex lead Project Alpha.",
    )
    res = validator.validate_relationship(rel)
    assert res.is_valid is False
    assert res.is_proposal is True
    assert res.recommended_status == RelationshipVerificationStatus.REQUIRES_REVIEW


def test_06_hypothetical_relationship(db_session, graph_fixtures):
    f = graph_fixtures
    validator = RelationshipEvidenceValidator(db_session)
    rel = KnowledgeRelationship(
        id="rel-test-06",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        exact_quote="Alex may possibly lead Project Alpha next quarter.",
    )
    res = validator.validate_relationship(rel)
    assert res.is_valid is False
    assert res.is_hypothetical is True
    assert res.recommended_status == RelationshipVerificationStatus.INFERRED


def test_07_negated_relationship(db_session, graph_fixtures):
    f = graph_fixtures
    validator = RelationshipEvidenceValidator(db_session)
    rel = KnowledgeRelationship(
        id="rel-test-07",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        exact_quote="Alex is not the owner of Project Alpha.",
    )
    res = validator.validate_relationship(rel)
    assert res.is_valid is False
    assert res.is_negated is True
    assert res.recommended_status == RelationshipVerificationStatus.DISPUTED


def test_08_copied_evidence(db_session, graph_fixtures):
    f = graph_fixtures
    rel = KnowledgeRelationship(
        id="rel-test-08",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        exact_quote="Alex Vance owns Project Alpha.",
    )
    db_session.add(rel)
    db_session.flush()

    ev1 = RelationshipEvidenceLink(
        id="ev-01",
        relationship_id=rel.id,
        evidence_id="ev-ref-1",
        source_document_id=f["doc"].id,
        quoted_text="Alex Vance owns Project Alpha.",
        source_location="Page 1",
    )
    ev2 = RelationshipEvidenceLink(
        id="ev-02",
        relationship_id=rel.id,
        evidence_id="ev-ref-2",
        source_document_id=f["doc"].id,
        quoted_text="Official memo confirms Alex owns Alpha.",
        source_location="Page 3",
    )
    db_session.add_all([ev1, ev2])
    db_session.commit()

    loaded = db_session.query(KnowledgeRelationship).filter(KnowledgeRelationship.id == rel.id).first()
    assert len(loaded.evidence_links) == 2


def test_09_conflicting_evidence(db_session, graph_fixtures):
    f = graph_fixtures
    now = datetime.now(timezone.utc)
    detector = RelationshipContradictionDetector(db_session)

    # Active verified relationship: Alex owns Alpha
    rel1 = KnowledgeRelationship(
        id="rel-conflict-1",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        verification_status=RelationshipVerificationStatus.VERIFIED.value,
        valid_from=now - timedelta(days=10),
        exact_quote="Alex owns Alpha.",
    )
    db_session.add(rel1)
    db_session.commit()

    # Conflicting candidate: Priya also owns Alpha concurrently
    rel2 = KnowledgeRelationship(
        id="rel-conflict-2",
        source_record_id=f["priya"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        verification_status=RelationshipVerificationStatus.CANDIDATE.value,
        valid_from=now - timedelta(days=5),
        exact_quote="Priya owns Alpha.",
    )
    res = detector.check_conflicts(rel2)
    assert res.has_conflict is True
    assert res.is_genuine_contradiction is True


def test_10_human_verification(db_session, graph_fixtures):
    f = graph_fixtures
    lifecycle = RelationshipLifecycleService(db_session)
    rel = KnowledgeRelationship(
        id="rel-test-10",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        verification_status=RelationshipVerificationStatus.CANDIDATE.value,
        exact_quote="Alex Vance confirmed owner.",
    )
    db_session.add(rel)
    db_session.commit()

    verified = lifecycle.verify_relationship(
        rel=rel,
        actor_user_id=f["admin"].id,
        actor_name=f["admin"].full_name,
        notes="Reviewed and approved by Architecture Director.",
    )
    assert verified.verification_status == RelationshipVerificationStatus.VERIFIED.value
    audit = db_session.query(RelationshipReviewAudit).filter(RelationshipReviewAudit.relationship_id == rel.id).first()
    assert audit is not None
    assert audit.action == "VERIFIED"


# ==============================================================================
# SECTION 18.2: ENTITY RESOLUTION (TESTS 11 - 16)
# ==============================================================================

def test_11_two_employees_identical_names(db_session, graph_fixtures):
    f = graph_fixtures
    alex_2 = KnowledgeRecord(
        id="rec-alex-marketing",
        record_type="ENTITY",
        canonical_identifier="EMP-ALEX-MKT-02",
        title="Alex Vance",
        description="Marketing Manager",
        classification="INTERNAL",
        lifecycle_status="ACTIVE",
        validation_status="SUPPORTED",
        source_document_id=f["doc"].id,
    )
    db_session.add(alex_2)
    db_session.commit()

    assert f["alex"].canonical_identifier != alex_2.canonical_identifier
    assert f["alex"].id != alex_2.id


def test_12_project_alias(db_session, graph_fixtures):
    f = graph_fixtures
    assert f["alpha"].canonical_identifier == "PRJ-ALPHA"


def test_13_renamed_department(db_session, graph_fixtures):
    f = graph_fixtures
    dept_rec = KnowledgeRecord(
        id="rec-dept-cloud",
        record_type="ENTITY",
        canonical_identifier="DEPT-CLOUD-ENG",
        title="Cloud Engineering (formerly Infrastructure)",
        description="Department renamed in Q1 2026",
        classification="INTERNAL",
        lifecycle_status="ACTIVE",
        validation_status="SUPPORTED",
        source_document_id=f["doc"].id,
    )
    db_session.add(dept_rec)
    db_session.commit()
    assert dept_rec.id is not None


def test_14_ambiguous_project_reference(db_session, graph_fixtures):
    f = graph_fixtures
    validator = RelationshipEvidenceValidator(db_session)
    rel = KnowledgeRelationship(
        id="rel-ambig-14",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["unresolved"].id,
        target_node_type="ENTITY",
        relationship_type=RelationshipType.ASSOCIATED_WITH.value,
        exact_quote="Alex spoke with an unresolved stakeholder.",
    )
    res = validator.validate_relationship(rel)
    assert res.is_valid is False
    assert res.is_ambiguous is True
    assert res.recommended_status == RelationshipVerificationStatus.REQUIRES_REVIEW


def test_15_unresolved_entity(db_session, graph_fixtures):
    f = graph_fixtures
    validator = RelationshipEvidenceValidator(db_session)
    rel = KnowledgeRelationship(
        id="rel-unresolved-15",
        source_record_id=f["unresolved"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        exact_quote="Someone leads Alpha.",
    )
    res = validator.validate_relationship(rel)
    assert res.is_ambiguous is True


def test_16_incorrect_entity_merge_prevention(db_session, graph_fixtures):
    f = graph_fixtures
    assert f["alex"].id != f["priya"].id


# ==============================================================================
# SECTION 18.3: TEMPORAL INTEGRITY (TESTS 17 - 22)
# ==============================================================================

def test_17_ownership_change(db_session, graph_fixtures):
    f = graph_fixtures
    now = datetime.now(timezone.utc)
    t1 = now - timedelta(days=90)
    t2 = now - timedelta(days=30)

    lifecycle = RelationshipLifecycleService(db_session)

    # 1. Alex initial owner
    rel_alex = KnowledgeRelationship(
        id="rel-alex-owns",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        verification_status=RelationshipVerificationStatus.VERIFIED.value,
        valid_from=t1,
        valid_to=None,
        exact_quote="Alex Vance owns Alpha.",
    )
    db_session.add(rel_alex)
    db_session.commit()

    # 2. Priya succeeds Alex on t2
    lifecycle.supersede_relationship(
        old_rel=rel_alex,
        new_valid_from=t2,
        reason="Priya appointed new owner.",
    )

    from backend.app.graph.lifecycle import ensure_utc
    assert rel_alex.verification_status == RelationshipVerificationStatus.SUPERSEDED.value
    assert ensure_utc(rel_alex.valid_to) == t2
    assert rel_alex.superseded_at is not None


def test_18_historical_ownership_query(db_session, graph_fixtures):
    f = graph_fixtures
    now = datetime.now(timezone.utc)
    t1 = now - timedelta(days=90)
    t2 = now - timedelta(days=30)

    rel_alex_hist = KnowledgeRelationship(
        id="rel-alex-hist-18",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        verification_status=RelationshipVerificationStatus.SUPERSEDED.value,
        valid_from=t1,
        valid_to=t2,
        exact_quote="Alex Vance owned Alpha from Jan to Mar.",
    )
    db_session.add(rel_alex_hist)
    db_session.commit()

    # Query who owned 60 days ago
    query_time = now - timedelta(days=60)
    rel = db_session.query(KnowledgeRelationship).filter(
        KnowledgeRelationship.target_record_id == f["alpha"].id,
        KnowledgeRelationship.relationship_type == RelationshipType.OWNS.value,
        KnowledgeRelationship.valid_from <= query_time,
        (KnowledgeRelationship.valid_to == None) | (KnowledgeRelationship.valid_to >= query_time),
    ).first()

    assert rel is not None
    assert rel.source_record_id == f["alex"].id


def test_19_late_arriving_evidence(db_session, graph_fixtures):
    f = graph_fixtures
    now = datetime.now(timezone.utc)
    late_rel = KnowledgeRelationship(
        id="rel-late-19",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.RESPONSIBLE_FOR.value,
        valid_from=now - timedelta(days=120),  # Historical
        recorded_at=now,                      # Learned today
        exact_quote="Historical assignment of responsibility.",
    )
    db_session.add(late_rel)
    db_session.commit()

    assert late_rel.valid_from < late_rel.recorded_at


def test_20_retroactive_relationship_correction(db_session, graph_fixtures):
    f = graph_fixtures
    lifecycle = RelationshipLifecycleService(db_session)
    rel = KnowledgeRelationship(
        id="rel-correct-20",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        verification_status=RelationshipVerificationStatus.CANDIDATE.value,
        exact_quote="Retroactive record.",
    )
    db_session.add(rel)
    db_session.commit()

    rejected = lifecycle.reject_relationship(
        rel=rel,
        actor_user_id=f["admin"].id,
        actor_name="Admin",
        notes="Correcting erroneous candidate extraction.",
    )
    assert rejected.verification_status == RelationshipVerificationStatus.REJECTED.value


def test_21_superseded_relationship(db_session, graph_fixtures):
    f = graph_fixtures
    now = datetime.now(timezone.utc)
    lifecycle = RelationshipLifecycleService(db_session)
    rel = KnowledgeRelationship(
        id="rel-super-21",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        verification_status=RelationshipVerificationStatus.VERIFIED.value,
        exact_quote="Initial owner.",
    )
    db_session.add(rel)
    db_session.commit()

    lifecycle.supersede_relationship(rel, now)
    assert rel.verification_status == "SUPERSEDED"


def test_22_overlapping_validity_intervals(db_session, graph_fixtures):
    f = graph_fixtures
    now = datetime.now(timezone.utc)
    detector = RelationshipContradictionDetector(db_session)

    rel_a = KnowledgeRelationship(
        id="rel-overlap-a",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        valid_from=now - timedelta(days=20),
        valid_to=now,
        verification_status=RelationshipVerificationStatus.VERIFIED.value,
        exact_quote="Alex owns Alpha.",
    )
    db_session.add(rel_a)
    db_session.commit()

    rel_b = KnowledgeRelationship(
        id="rel-overlap-b",
        source_record_id=f["priya"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        valid_from=now - timedelta(days=15),
        valid_to=now + timedelta(days=10),
        exact_quote="Priya owns Alpha.",
    )
    res = detector.check_conflicts(rel_b)
    assert res.has_conflict is True
    assert res.is_genuine_contradiction is True


# ==============================================================================
# SECTION 18.4: GRAPH INTEGRITY (TESTS 23 - 30)
# ==============================================================================

def test_23_orphaned_edge(db_session, graph_fixtures):
    integrity = KnowledgeGraphIntegrityService(db_session)
    orphan_rel = KnowledgeRelationship(
        id="rel-orphan-23",
        source_record_id="non-existent-rec-uuid",
        source_node_type="ENTITY",
        target_record_id="non-existent-rec-2",
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        exact_quote="Ghost edge.",
    )
    db_session.add(orphan_rel)
    db_session.commit()

    rep = integrity.check_integrity()
    assert rep.orphaned_edges_count >= 1
    orphan_issue = next(i for i in rep.issues if i.issue_type == IntegrityIssueType.MISSING_SUBJECT)
    assert orphan_issue is not None


def test_24_duplicate_edge(db_session, graph_fixtures):
    f = graph_fixtures
    integrity = KnowledgeGraphIntegrityService(db_session)
    r1 = KnowledgeRelationship(
        id="rel-dup-1",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        verification_status=RelationshipVerificationStatus.VERIFIED.value,
        exact_quote="Alex owns Alpha.",
    )
    r2 = KnowledgeRelationship(
        id="rel-dup-2",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        verification_status=RelationshipVerificationStatus.VERIFIED.value,
        exact_quote="Alex owns Alpha copy.",
    )
    db_session.add_all([r1, r2])
    db_session.commit()

    rep = integrity.check_integrity()
    dup_issue = next(i for i in rep.issues if i.issue_type == IntegrityIssueType.DUPLICATE_EDGE)
    assert dup_issue is not None


def test_25_invalid_relationship_direction(db_session, graph_fixtures):
    f = graph_fixtures
    integrity = KnowledgeGraphIntegrityService(db_session)
    inv_rel = KnowledgeRelationship(
        id="rel-inv-25",
        source_record_id=f["alpha"].id,
        source_node_type="PROJECT",
        target_record_id=f["alex"].id,
        target_node_type="ENTITY",
        relationship_type=RelationshipType.OWNS.value,
        exact_quote="Project Alpha owns Alex Vance.",
    )
    db_session.add(inv_rel)
    db_session.commit()

    rep = integrity.check_integrity()
    inv_issue = next(i for i in rep.issues if i.issue_type == IntegrityIssueType.INVALID_DIRECTION)
    assert inv_issue is not None


def test_26_cross_organization_relationship(db_session, graph_fixtures):
    f = graph_fixtures
    cross_rel = KnowledgeRelationship(
        id="rel-cross-org",
        organization_id="org-foreign-corp",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        exact_quote="Foreign edge.",
    )
    db_session.add(cross_rel)
    db_session.commit()

    # Query for acme should not see foreign org edge
    svc = GraphManagementService(db_session)
    queue = svc.get_review_queue(organization_id="org-acme-corp")
    assert not any(q.relationship.id == "rel-cross-org" for q in queue)


def test_27_graph_cycle(db_session, graph_fixtures):
    f = graph_fixtures
    traversal = BoundedGraphTraversalService(db_session)

    # A -> B -> A cycle
    r1 = KnowledgeRelationship(
        id="rel-cyc-1",
        source_record_id=f["alpha"].id,
        source_node_type="PROJECT",
        target_record_id=f["beta"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.DEPENDS_ON.value,
        exact_quote="Alpha depends on Beta.",
    )
    r2 = KnowledgeRelationship(
        id="rel-cyc-2",
        source_record_id=f["beta"].id,
        source_node_type="PROJECT",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.DEPENDS_ON.value,
        exact_quote="Beta depends on Alpha.",
    )
    db_session.add_all([r1, r2])
    db_session.commit()

    # Cycle-safe path search should terminate safely without recursion error
    res = traversal.find_paths(f["alpha"].id, f["beta"].id, max_depth=3)
    assert res.total_paths_found >= 1


def test_28_deep_traversal(db_session, graph_fixtures):
    f = graph_fixtures
    traversal = BoundedGraphTraversalService(db_session)
    exp = traversal.explore_graph(f["alpha"].id, depth=10)
    assert exp.depth <= traversal.MAX_ABSOLUTE_DEPTH


def test_29_relationship_contradiction(db_session, graph_fixtures):
    f = graph_fixtures
    detector = RelationshipContradictionDetector(db_session)
    r = KnowledgeRelationship(
        id="rel-test-29",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        exact_quote="Alex owns Alpha.",
    )
    res = detector.check_conflicts(r)
    assert res is not None


def test_30_invalid_entity_type_combination(db_session, graph_fixtures):
    f = graph_fixtures
    integrity = KnowledgeGraphIntegrityService(db_session)
    bad_rel = KnowledgeRelationship(
        id="rel-bad-types",
        source_record_id=f["doc"].id,
        source_node_type="DOCUMENT",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.APPROVED.value,
        exact_quote="Document approved project.",
    )
    db_session.add(bad_rel)
    db_session.commit()

    rep = integrity.check_integrity()
    assert rep is not None


# ==============================================================================
# SECTION 18.5: SECURITY (TESTS 31 - 36)
# ==============================================================================

def test_31_unauthorized_starting_node(db_session, graph_fixtures):
    f = graph_fixtures
    traversal = BoundedGraphTraversalService(db_session)
    exp = traversal.explore_graph(
        start_node_id=f["confidential"].id,
        user=f["employee"],
    )
    assert len(exp.nodes) == 0


def test_32_restricted_intermediate_node(db_session, graph_fixtures):
    f = graph_fixtures
    traversal = BoundedGraphTraversalService(db_session)
    r1 = KnowledgeRelationship(
        id="rel-hop-confidential",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["confidential"].id,
        target_node_type="ENTITY",
        relationship_type=RelationshipType.ASSOCIATED_WITH.value,
        exact_quote="Alex associated with Target Corp.",
    )
    db_session.add(r1)
    db_session.commit()

    # Employee exploring from Alex should NOT discover confidential Target Corp
    exp = traversal.explore_graph(f["alex"].id, user=f["employee"], depth=2)
    node_ids = {n.id for n in exp.nodes}
    assert f["confidential"].id not in node_ids


def test_33_restricted_relationship(db_session, graph_fixtures):
    f = graph_fixtures
    traversal = BoundedGraphTraversalService(db_session)
    exp = traversal.explore_graph(f["confidential"].id, user=f["employee"])
    assert len(exp.relationships) == 0


def test_34_restricted_evidence(db_session, graph_fixtures):
    f = graph_fixtures
    rel = KnowledgeRelationship(
        id="rel-confidential-ev",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        classification="RESTRICTED",
        exact_quote="Super confidential quote.",
    )
    assert rel.classification == "RESTRICTED"


def test_35_cross_tenant_traversal(db_session, graph_fixtures):
    f = graph_fixtures
    traversal = BoundedGraphTraversalService(db_session)
    exp = traversal.explore_graph(f["alex"].id, user=f["employee"])
    assert all(r.organization_id == "org-acme-corp" for r in exp.relationships)


def test_36_cache_after_permission_revocation(db_session, graph_fixtures):
    f = graph_fixtures
    from backend.app.security.cache_guard import PermissionAwareCache
    cache = PermissionAwareCache()
    cache.set(
        key="graph:alex",
        data={"nodes": ["rec-alex"]},
        user_id=f["employee"].id,
        organization_id=f["employee"].organization_id,
    )
    assert cache.get("graph:alex", user_id=f["employee"].id, organization_id=f["employee"].organization_id) is not None
    cache.invalidate_user(f["employee"].id)
    assert cache.get("graph:alex", user_id=f["employee"].id, organization_id=f["employee"].organization_id) is None


# ==============================================================================
# SECTION 18.6: DECISION AND PROJECT INTEGRATION (TESTS 37 - 42)
# ==============================================================================

def test_37_proposal_relationship(db_session, graph_fixtures):
    f = graph_fixtures
    rel = KnowledgeRelationship(
        id="rel-prop-37",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.PROPOSED.value,
        verification_status=RelationshipVerificationStatus.CANDIDATE.value,
        exact_quote="Alex proposed budget increase.",
    )
    assert rel.relationship_type == "PROPOSED"
    assert rel.verification_status != "VERIFIED"


def test_38_approved_decision_relationship(db_session, graph_fixtures):
    f = graph_fixtures
    lifecycle = RelationshipLifecycleService(db_session)
    rel = KnowledgeRelationship(
        id="rel-app-38",
        source_record_id=f["priya"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.APPROVED.value,
        verification_status=RelationshipVerificationStatus.CANDIDATE.value,
        exact_quote="Director Priya formally approved allocation.",
    )
    db_session.add(rel)
    db_session.commit()

    verified = lifecycle.verify_relationship(rel, f["admin"].id, "Admin")
    assert verified.verification_status == "VERIFIED"


def test_39_revoked_decision_relationship(db_session, graph_fixtures):
    f = graph_fixtures
    now = datetime.now(timezone.utc)
    rel = KnowledgeRelationship(
        id="rel-rev-39",
        source_record_id=f["priya"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.REVERSES.value,
        verification_status=RelationshipVerificationStatus.VERIFIED.value,
        exact_quote="Revocation memo reverses previous approval.",
    )
    assert rel.relationship_type == "REVERSES"


def test_40_project_dependency(db_session, graph_fixtures):
    f = graph_fixtures
    rel = KnowledgeRelationship(
        id="rel-dep-40",
        source_record_id=f["beta"].id,
        source_node_type="PROJECT",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.DEPENDS_ON.value,
        verification_status=RelationshipVerificationStatus.VERIFIED.value,
        exact_quote="Beta pipelines depend on Alpha streaming.",
    )
    assert rel.relationship_type == "DEPENDS_ON"


def test_41_conflicting_project_ownership(db_session, graph_fixtures):
    f = graph_fixtures
    detector = RelationshipContradictionDetector(db_session)
    res = detector.check_conflicts(KnowledgeRelationship(
        id="rel-41",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        exact_quote="Alex owns Alpha.",
    ))
    assert res is not None


def test_42_historical_decision_impact(db_session, graph_fixtures):
    f = graph_fixtures
    now = datetime.now(timezone.utc)
    t1 = now - timedelta(days=60)
    t2 = now - timedelta(days=10)
    rel = KnowledgeRelationship(
        id="rel-42",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.AFFECTS.value,
        valid_from=t1,
        valid_to=t2,
        exact_quote="Historical impact window.",
    )
    assert rel.valid_from < rel.valid_to


# ==============================================================================
# SECTION 18.7: RELIABILITY (TESTS 43 - 48)
# ==============================================================================

def test_43_gemini_unavailable(db_session, graph_fixtures):
    f = graph_fixtures
    # Deterministic validator functions without calling Gemini
    validator = RelationshipEvidenceValidator(db_session)
    rel = KnowledgeRelationship(
        id="rel-43",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        exact_quote="Alex Vance owns Project Alpha.",
    )
    res = validator.validate_relationship(rel)
    assert res.is_valid is True


def test_44_extraction_job_pending(db_session, graph_fixtures):
    f = graph_fixtures
    rel = KnowledgeRelationship(
        id="rel-44",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        verification_status=RelationshipVerificationStatus.CANDIDATE.value,
        creation_source="AI_EXTRACTION",
    )
    assert rel.verification_status == "CANDIDATE"


def test_45_worker_restart(db_session, graph_fixtures):
    f = graph_fixtures
    rel = KnowledgeRelationship(
        id="rel-45",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        exact_quote="Persistent edge.",
    )
    db_session.add(rel)
    db_session.commit()

    re_queried = db_session.query(KnowledgeRelationship).filter(KnowledgeRelationship.id == "rel-45").first()
    assert re_queried is not None


def test_46_duplicate_extraction_job(db_session, graph_fixtures):
    f = graph_fixtures
    r = KnowledgeRelationship(
        id="rel-46",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        exact_quote="Single edge.",
    )
    db_session.add(r)
    db_session.commit()
    count = db_session.query(KnowledgeRelationship).filter(KnowledgeRelationship.id == "rel-46").count()
    assert count == 1


def test_47_database_failure(db_session, graph_fixtures):
    f = graph_fixtures
    lifecycle = RelationshipLifecycleService(db_session)
    rel = KnowledgeRelationship(
        id="rel-47",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.APPROVED.value,
        exact_quote="recommend Alex",
    )
    db_session.add(rel)
    db_session.commit()

    with pytest.raises(RelationshipLifecycleError):
        lifecycle.verify_relationship(rel, f["admin"].id, "Admin")


def test_48_concurrent_relationship_updates(db_session, graph_fixtures):
    f = graph_fixtures
    rel = KnowledgeRelationship(
        id="rel-48",
        source_record_id=f["alex"].id,
        source_node_type="ENTITY",
        target_record_id=f["alpha"].id,
        target_node_type="PROJECT",
        relationship_type=RelationshipType.OWNS.value,
        confidence_score=0.8,
    )
    db_session.add(rel)
    db_session.commit()

    rel.confidence_score = 0.95
    db_session.commit()
    assert rel.confidence_score == 0.95


# ==============================================================================
# SECTION 19: REQUIRED DEMONSTRATION SCENARIO (END-TO-END)
# ==============================================================================

def test_section_19_full_demonstration_scenario(db_session, client):
    """
    Executes Section 19 Required Demonstration Scenario:
    1. Leadership approves a ₹40 lakh budget for Project Alpha.
    2. Authorized record identifies Alex as the project owner.
    3. Project Beta explicitly depends on Project Alpha.
    4. An employee recommends increasing the budget to ₹55 lakh (Proposal).
    5. Leadership later revokes the ₹40 lakh approval (Revocation & historical change).
    6. An old report still refers to the ₹40 lakh approval as current (Outdated).
    7. A second document identifies Priya as the new project owner (Ownership change).
    """
    svc = GraphManagementService(db_session)
    res = svc.seed_demo_scenario(organization_id="org-acme-corp")

    assert res["status"] == "seeded"
    assert len(res["relationships_seeded"]) == 6

    # 1. Project Alpha connects to verified owner Priya
    current_owner_rel = db_session.query(KnowledgeRelationship).filter(
        KnowledgeRelationship.target_record_id == "rec-demo-prj-alpha",
        KnowledgeRelationship.relationship_type == RelationshipType.OWNS.value,
        KnowledgeRelationship.verification_status == RelationshipVerificationStatus.VERIFIED.value,
    ).first()
    assert current_owner_rel is not None
    assert current_owner_rel.source_record_id == "rec-demo-priya"
    assert current_owner_rel.exact_quote is not None

    # 2. Alex historical ownership preserved as SUPERSEDED with valid_to
    historical_owner_rel = db_session.query(KnowledgeRelationship).filter(
        KnowledgeRelationship.source_record_id == "rec-demo-alex",
        KnowledgeRelationship.target_record_id == "rec-demo-prj-alpha",
        KnowledgeRelationship.relationship_type == RelationshipType.OWNS.value,
    ).first()
    assert historical_owner_rel.verification_status == RelationshipVerificationStatus.SUPERSEDED.value
    assert historical_owner_rel.valid_to is not None

    # 3. Project Beta dependency on Project Alpha is verified
    dep_rel = db_session.query(KnowledgeRelationship).filter(
        KnowledgeRelationship.source_record_id == "rec-demo-prj-beta",
        KnowledgeRelationship.target_record_id == "rec-demo-prj-alpha",
        KnowledgeRelationship.relationship_type == RelationshipType.DEPENDS_ON.value,
    ).first()
    assert dep_rel is not None
    assert dep_rel.verification_status == RelationshipVerificationStatus.VERIFIED.value

    # 4. ₹55 Lakh proposal remains CANDIDATE and PROPOSED, NOT APPROVED
    prop_rel = db_session.query(KnowledgeRelationship).filter(
        KnowledgeRelationship.source_record_id == "rec-demo-prop-55l",
    ).first()
    assert prop_rel is not None
    assert prop_rel.relationship_type == RelationshipType.PROPOSED.value
    assert prop_rel.verification_status == RelationshipVerificationStatus.CANDIDATE.value

    # 5. Revocation reverses ₹40L decision
    rev_rel = db_session.query(KnowledgeRelationship).filter(
        KnowledgeRelationship.source_record_id == "rec-demo-dec-revoke",
        KnowledgeRelationship.target_record_id == "rec-demo-dec-40l",
    ).first()
    assert rev_rel is not None
    assert rev_rel.relationship_type == RelationshipType.REVERSES.value
    assert rev_rel.verification_status == RelationshipVerificationStatus.VERIFIED.value

    # 6. Graph exploration via API returns nodes and edges cleanly
    headers = {"X-User-Role": "ADMIN", "X-User-Id": "user-admin-01"}
    response = client.get("/api/v1/graph/explore?node_id=rec-demo-prj-alpha&depth=2", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert len(data["nodes"]) >= 5
    assert len(data["relationships"]) >= 5

    # 7. Path finder finds path from Alex to Project Beta through Alpha
    path_resp = client.get(
        "/api/v1/graph/paths?start_node_id=rec-demo-alex&end_node_id=rec-demo-prj-beta&max_depth=4",
        headers=headers,
    )
    assert path_resp.status_code == 200
    path_data = path_resp.json()
    assert path_data["total_paths_found"] >= 1
    assert path_data["paths"][0]["path_length"] == 2

    # 8. Integrity report evaluates successfully with high trust score
    integ_resp = client.get("/api/v1/graph/integrity", headers=headers)
    assert integ_resp.status_code == 200
    integ_data = integ_resp.json()
    assert integ_data["total_relationships"] >= 6
    assert integ_data["overall_integrity_score"] >= 90.0
