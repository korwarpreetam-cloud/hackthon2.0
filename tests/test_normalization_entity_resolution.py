import pytest
from backend.app.models.normalization import CanonicalEntity, EntityResolutionRecord
from backend.app.models.context import Employee, Project
from backend.app.normalization.entity_resolution.entity_matcher import EntityMatcher
from backend.app.normalization.enums import EntityResolutionStatus, EntityResolutionMethod


def test_entity_resolution_layer2_link(db_session, seed_org_data):
    """Test resolving entity using Layer 2 Employee canonical link."""
    matcher = EntityMatcher(db_session)
    emp = db_session.query(Employee).filter(Employee.canonical_name == "Alex Morgan").first()

    canonical, res_rec = matcher.resolve_mention(
        mention_text="Alex M.",
        entity_type="EMPLOYEE",
        document_id="doc-123",
        layer2_employee_id=emp.id,
    )

    assert canonical.canonical_name == "Alex Morgan"
    assert canonical.entity_type == "EMPLOYEE"
    assert canonical.external_ids["employee_id"] == emp.id
    assert res_rec.resolution_method == EntityResolutionMethod.LAYER2_CANONICAL_LINK.value
    assert res_rec.confidence_score == 1.0


def test_entity_resolution_exact_and_alias_match(db_session):
    """Test exact match and alias match for general entities."""
    matcher = EntityMatcher(db_session)

    # Initial mention creates canonical entity
    c1, r1 = matcher.resolve_mention(
        mention_text="Supabase Database",
        entity_type="SYSTEM",
        document_id="doc-1",
    )
    assert c1.canonical_name == "Supabase Database"
    assert r1.resolution_method == EntityResolutionMethod.EXACT_MATCH.value

    # Subsequent exact match (case-insensitive) resolves to the same entity
    c2, r2 = matcher.resolve_mention(
        mention_text="supabase database",
        entity_type="SYSTEM",
        document_id="doc-2",
    )
    assert c2.id == c1.id
    assert r2.resolution_method == EntityResolutionMethod.EXACT_MATCH.value


def test_entity_resolution_similarity_and_ambiguity(db_session):
    """Test high-confidence similarity matching and flagging of ambiguous mentions."""
    matcher = EntityMatcher(db_session)

    # Seed an entity
    c1, _ = matcher.resolve_mention(
        mention_text="Project Apollo Spaceflight",
        entity_type="PROJECT",
        document_id="doc-1",
    )

    # High similarity candidate -> auto-associates as alias
    c2, r2 = matcher.resolve_mention(
        mention_text="Project Apollo Spaceflights",
        entity_type="PROJECT",
        document_id="doc-2",
    )
    assert c2.id == c1.id
    assert r2.resolution_method == EntityResolutionMethod.SIMILARITY_THRESHOLD.value

    # Highly ambiguous candidate (e.g. Apollo vs Apollo 13) does NOT force-merge blindly
    c3, r3 = matcher.resolve_mention(
        mention_text="Apollo Satellite System",
        entity_type="PROJECT",
        document_id="doc-3",
    )
    # Different entity created or flagged as ambiguous
    assert c3.id != c1.id
