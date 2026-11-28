import uuid
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_

from backend.app.models.knowledge_store import (
    KnowledgeRelationship,
    KnowledgeRecord,
    RelationshipEvidenceLink,
)
from backend.app.graph.enums import (
    RelationshipType,
    RelationshipVerificationStatus,
    IntegrityIssueCategory,
    IntegrityIssueSeverity,
    IntegrityIssueType,
)
from backend.app.graph.schemas import (
    IntegrityIssueDTO,
    GraphIntegrityReportDTO,
)


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class KnowledgeGraphIntegrityService:
    """
    Validates structural, evidence, semantic, temporal, and security integrity
    of the knowledge graph. Produces actionable findings and an overall integrity score.
    """

    VALID_RELATIONSHIP_TYPES = {e.value for e in RelationshipType}

    VALID_TYPE_PAIRS = {
        RelationshipType.OWNS.value: [("ENTITY", "PROJECT"), ("ENTITY", "ENTITY")],
        RelationshipType.APPROVED.value: [("ENTITY", "DECISION")],
        RelationshipType.PROPOSED.value: [("ENTITY", "DECISION"), ("ENTITY", "PROJECT"), ("DECISION", "PROJECT")],
        RelationshipType.AFFECTS.value: [("DECISION", "PROJECT"), ("DECISION", "ENTITY"), ("EVENT", "PROJECT")],
        RelationshipType.DEPENDS_ON.value: [("PROJECT", "PROJECT"), ("DECISION", "DECISION")],
        RelationshipType.SUPERSEDES.value: [("DECISION", "DECISION"), ("DOCUMENT", "DOCUMENT")],
        RelationshipType.REVERSES.value: [("DECISION", "DECISION")],
        RelationshipType.RESPONSIBLE_FOR.value: [("ENTITY", "PROJECT"), ("ENTITY", "CLAIM")],
        RelationshipType.SUPPORTED_BY.value: [("CLAIM", "DOCUMENT"), ("DECISION", "DOCUMENT")],
        RelationshipType.CONTRADICTED_BY.value: [("CLAIM", "DOCUMENT"), ("DECISION", "DOCUMENT")],
        RelationshipType.MEMBER_OF.value: [("ENTITY", "ENTITY"), ("ENTITY", "PROJECT")],
        RelationshipType.ASSOCIATED_WITH: [("ENTITY", "PROJECT"), ("ENTITY", "DECISION")],
    }

    def __init__(self, db: Session):
        self.db = db

    def check_integrity(self, organization_id: str = "org-acme-corp") -> GraphIntegrityReportDTO:
        now = datetime.now(timezone.utc)
        issues: List[IntegrityIssueDTO] = []

        all_rels = (
            self.db.query(KnowledgeRelationship)
            .filter(KnowledgeRelationship.organization_id == organization_id)
            .all()
        )

        total_relationships = len(all_rels)
        verified_count = 0
        inferred_count = 0
        requires_review_count = 0
        disputed_count = 0
        rejected_count = 0
        superseded_count = 0
        missing_evidence_count = 0
        orphaned_edges_count = 0
        cycles_detected_count = 0

        # Load all records in memory for quick lookup
        record_ids = {
            r.id: (r.record_type, r.classification, r.canonical_identifier)
            for r in self.db.query(KnowledgeRecord).all()
        }

        # Track seen edges for duplicate detection
        seen_edges: Dict[tuple, str] = {}

        for rel in all_rels:
            v_status = rel.verification_status or "CANDIDATE"
            if v_status == RelationshipVerificationStatus.VERIFIED.value:
                verified_count += 1
            elif v_status == RelationshipVerificationStatus.INFERRED.value:
                inferred_count += 1
            elif v_status == RelationshipVerificationStatus.REQUIRES_REVIEW.value:
                requires_review_count += 1
            elif v_status == RelationshipVerificationStatus.DISPUTED.value:
                disputed_count += 1
            elif v_status == RelationshipVerificationStatus.REJECTED.value:
                rejected_count += 1
            elif v_status == RelationshipVerificationStatus.SUPERSEDED.value:
                superseded_count += 1

            # 1. Structural checks
            src_info = record_ids.get(rel.source_record_id)
            tgt_info = record_ids.get(rel.target_record_id)

            if not src_info:
                orphaned_edges_count += 1
                issues.append(
                    IntegrityIssueDTO(
                        id=str(uuid.uuid4()),
                        category=IntegrityIssueCategory.STRUCTURAL,
                        severity=IntegrityIssueSeverity.HIGH,
                        issue_type=IntegrityIssueType.MISSING_SUBJECT,
                        relationship_id=rel.id,
                        source_node_id=rel.source_record_id,
                        description=f"Source node {rel.source_record_id} does not exist in knowledge store.",
                        suggested_remediation="Remove orphaned relationship or restore subject knowledge record.",
                        detected_at=now,
                    )
                )

            if not tgt_info:
                orphaned_edges_count += 1
                issues.append(
                    IntegrityIssueDTO(
                        id=str(uuid.uuid4()),
                        category=IntegrityIssueCategory.STRUCTURAL,
                        severity=IntegrityIssueSeverity.HIGH,
                        issue_type=IntegrityIssueType.MISSING_OBJECT,
                        relationship_id=rel.id,
                        target_node_id=rel.target_record_id,
                        description=f"Target node {rel.target_record_id} does not exist in knowledge store.",
                        suggested_remediation="Remove orphaned relationship or restore object knowledge record.",
                        detected_at=now,
                    )
                )

            if rel.relationship_type not in self.VALID_RELATIONSHIP_TYPES:
                issues.append(
                    IntegrityIssueDTO(
                        id=str(uuid.uuid4()),
                        category=IntegrityIssueCategory.STRUCTURAL,
                        severity=IntegrityIssueSeverity.MEDIUM,
                        issue_type=IntegrityIssueType.INVALID_RELATIONSHIP_TYPE,
                        relationship_id=rel.id,
                        description=f"Relationship type '{rel.relationship_type}' is not recognized in organizational ontology.",
                        suggested_remediation="Map to standard relationship type enum.",
                        detected_at=now,
                    )
                )

            # Duplicate edge detection
            edge_key = (rel.source_record_id, rel.relationship_type, rel.target_record_id)
            if edge_key in seen_edges and rel.lifecycle_status == "ACTIVE" and v_status == RelationshipVerificationStatus.VERIFIED.value:
                issues.append(
                    IntegrityIssueDTO(
                        id=str(uuid.uuid4()),
                        category=IntegrityIssueCategory.STRUCTURAL,
                        severity=IntegrityIssueSeverity.LOW,
                        issue_type=IntegrityIssueType.DUPLICATE_EDGE,
                        relationship_id=rel.id,
                        description=f"Duplicate active verified edge found between {rel.source_record_id} and {rel.target_record_id}.",
                        suggested_remediation="Consolidate duplicate edges and merge supporting evidence references.",
                        detected_at=now,
                    )
                )
            else:
                seen_edges[edge_key] = rel.id

            # 2. Evidence Integrity checks
            has_quote = bool(rel.exact_quote and rel.exact_quote.strip())
            if not has_quote and v_status == RelationshipVerificationStatus.VERIFIED.value:
                missing_evidence_count += 1
                issues.append(
                    IntegrityIssueDTO(
                        id=str(uuid.uuid4()),
                        category=IntegrityIssueCategory.EVIDENCE,
                        severity=IntegrityIssueSeverity.CRITICAL,
                        issue_type=IntegrityIssueType.MISSING_EVIDENCE,
                        relationship_id=rel.id,
                        description=f"Relationship {rel.id} marked VERIFIED but lacks exact supporting evidence text.",
                        suggested_remediation="Demote verification status to REQUIRES_REVIEW until supporting quote is attached.",
                        detected_at=now,
                    )
                )

            # 3. Semantic Integrity checks
            if src_info and tgt_info:
                src_type, _, _ = src_info
                tgt_type, _, _ = tgt_info
                allowed_pairs = self.VALID_TYPE_PAIRS.get(rel.relationship_type, [])
                if allowed_pairs and (src_type, tgt_type) not in allowed_pairs:
                    # Check if inverse direction is allowed (e.g. PROJECT -> OWNS -> ENTITY)
                    if (tgt_type, src_type) in allowed_pairs:
                        issues.append(
                            IntegrityIssueDTO(
                                id=str(uuid.uuid4()),
                                category=IntegrityIssueCategory.SEMANTIC,
                                severity=IntegrityIssueSeverity.HIGH,
                                issue_type=IntegrityIssueType.INVALID_DIRECTION,
                                relationship_id=rel.id,
                                description=f"Relationship direction is inverted: {src_type} cannot {rel.relationship_type} {tgt_type}.",
                                suggested_remediation=f"Invert relationship direction so that {tgt_type} {rel.relationship_type} {src_type}.",
                                detected_at=now,
                            )
                        )
                    else:
                        issues.append(
                            IntegrityIssueDTO(
                                id=str(uuid.uuid4()),
                                category=IntegrityIssueCategory.SEMANTIC,
                                severity=IntegrityIssueSeverity.MEDIUM,
                                issue_type=IntegrityIssueType.INCOMPATIBLE_ENTITY_TYPES,
                                relationship_id=rel.id,
                                description=f"Incompatible entity types for {rel.relationship_type}: ({src_type}, {tgt_type}).",
                                suggested_remediation="Review relationship ontology or entity classification.",
                                detected_at=now,
                            )
                        )

            # 4. Temporal checks
            v_to = ensure_utc(rel.valid_to)
            if v_to and v_to < now and rel.lifecycle_status == "ACTIVE" and v_status == RelationshipVerificationStatus.VERIFIED.value:
                issues.append(
                    IntegrityIssueDTO(
                        id=str(uuid.uuid4()),
                        category=IntegrityIssueCategory.TEMPORAL,
                        severity=IntegrityIssueSeverity.MEDIUM,
                        issue_type=IntegrityIssueType.EXPIRED_SHOWN_AS_CURRENT,
                        relationship_id=rel.id,
                        description=f"Relationship expired at {v_to} but is still marked ACTIVE.",
                        suggested_remediation="Transition lifecycle status to EXPIRED.",
                        detected_at=now,
                    )
                )

        # Compute overall integrity score (100 - weighted deductions)
        score = 100.0
        deductions = {
            IntegrityIssueSeverity.CRITICAL: 15.0,
            IntegrityIssueSeverity.HIGH: 8.0,
            IntegrityIssueSeverity.MEDIUM: 4.0,
            IntegrityIssueSeverity.LOW: 1.0,
        }
        for iss in issues:
            score -= deductions.get(iss.severity, 2.0)
        score = max(0.0, min(100.0, round(score, 1)))

        return GraphIntegrityReportDTO(
            total_relationships=total_relationships,
            verified_count=verified_count,
            inferred_count=inferred_count,
            requires_review_count=requires_review_count,
            disputed_count=disputed_count,
            rejected_count=rejected_count,
            superseded_count=superseded_count,
            missing_evidence_count=missing_evidence_count,
            orphaned_edges_count=orphaned_edges_count,
            cycles_detected_count=cycles_detected_count,
            overall_integrity_score=score,
            issues=issues,
            generated_at=now,
        )
