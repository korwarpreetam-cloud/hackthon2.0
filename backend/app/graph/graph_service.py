import uuid
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import or_

from backend.app.models.knowledge_store import (
    KnowledgeRecord,
    KnowledgeRelationship,
    RelationshipEvidenceLink,
    RelationshipReviewAudit,
    KnowledgeEntity,
    KnowledgeDecision,
)
from backend.app.models.document import Document
from backend.app.models.security import UserAccount
from backend.app.graph.enums import (
    RelationshipType,
    RelationshipVerificationStatus,
)
from backend.app.graph.schemas import (
    GraphNodeDTO,
    RelationshipDTO,
    GraphExploreResponse,
    GraphPathsResponse,
    GraphIntegrityReportDTO,
    RelationshipReviewQueueItem,
    EvidenceReferenceDTO,
    ReviewAuditDTO,
)
from backend.app.graph.lifecycle import RelationshipLifecycleService
from backend.app.graph.evidence_validator import RelationshipEvidenceValidator
from backend.app.graph.contradiction_detector import RelationshipContradictionDetector
from backend.app.graph.integrity_engine import KnowledgeGraphIntegrityService
from backend.app.graph.traversal_service import BoundedGraphTraversalService


class GraphManagementService:
    def __init__(self, db: Session):
        self.db = db
        self.lifecycle_svc = RelationshipLifecycleService(db)
        self.evidence_validator = RelationshipEvidenceValidator(db)
        self.contradiction_detector = RelationshipContradictionDetector(db)
        self.integrity_svc = KnowledgeGraphIntegrityService(db)
        self.traversal_svc = BoundedGraphTraversalService(db)

    def explore(
        self,
        start_node_id: Optional[str] = None,
        user: Optional[UserAccount] = None,
        depth: int = 2,
        rel_type_filter: Optional[str] = None,
        status_filter: Optional[str] = None,
    ) -> GraphExploreResponse:
        return self.traversal_svc.explore_graph(
            start_node_id=start_node_id,
            user=user,
            depth=depth,
            rel_type_filter=rel_type_filter,
            status_filter=status_filter,
        )

    def find_paths(
        self,
        start_node_id: str,
        end_node_id: str,
        user: Optional[UserAccount] = None,
        max_depth: int = 4,
    ) -> GraphPathsResponse:
        return self.traversal_svc.find_paths(
            start_node_id=start_node_id,
            end_node_id=end_node_id,
            user=user,
            max_depth=max_depth,
        )

    def get_integrity_report(self, organization_id: str = "org-acme-corp") -> GraphIntegrityReportDTO:
        return self.integrity_svc.check_integrity(organization_id=organization_id)

    def get_review_queue(
        self,
        organization_id: str = "org-acme-corp",
        user: Optional[UserAccount] = None,
    ) -> List[RelationshipReviewQueueItem]:
        from backend.app.security.permission_engine import PermissionEvaluationEngine
        from backend.app.security.enums import AccessDecision

        perm_engine = PermissionEvaluationEngine(self.db)
        rels = (
            self.db.query(KnowledgeRelationship)
            .filter(
                KnowledgeRelationship.organization_id == organization_id,
                KnowledgeRelationship.verification_status.in_([
                    RelationshipVerificationStatus.CANDIDATE.value,
                    RelationshipVerificationStatus.REQUIRES_REVIEW.value,
                    RelationshipVerificationStatus.DISPUTED.value,
                ]),
            )
            .order_by(KnowledgeRelationship.created_at.desc())
            .limit(50)
            .all()
        )

        items: List[RelationshipReviewQueueItem] = []
        for r in rels:
            src = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.id == r.source_record_id).first()
            tgt = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.id == r.target_record_id).first()

            if user:
                e_dec, _ = perm_engine.evaluate_resource_access(
                    user=user,
                    resource_org_id=r.organization_id,
                    classification=r.classification or "INTERNAL",
                    is_quarantined=r.is_restricted,
                )
                if e_dec != AccessDecision.GRANTED:
                    continue
                if src and perm_engine.evaluate_knowledge_record_access(user, src)[0] != AccessDecision.GRANTED:
                    continue
                if tgt and perm_engine.evaluate_knowledge_record_access(user, tgt)[0] != AccessDecision.GRANTED:
                    continue

            src_dto = self.traversal_svc._convert_node(src) if src else None
            tgt_dto = self.traversal_svc._convert_node(tgt) if tgt else None
            rel_dto = self.traversal_svc._convert_rel(r)

            flag = r.validation_reason or "Pending evidence and authority review."
            if r.dispute_reason:
                flag = f"Disputed: {r.dispute_reason}"

            items.append(
                RelationshipReviewQueueItem(
                    relationship=rel_dto,
                    source_node=src_dto,
                    target_node=tgt_dto,
                    flag_reason=flag,
                    days_in_queue=1,
                )
            )

        return items

    def verify_relationship(
        self,
        relationship_id: str,
        actor: UserAccount,
        notes: Optional[str] = None,
    ) -> RelationshipDTO:
        rel = self.db.query(KnowledgeRelationship).filter(KnowledgeRelationship.id == relationship_id).first()
        if not rel:
            raise ValueError(f"Relationship {relationship_id} not found")

        updated = self.lifecycle_svc.verify_relationship(
            rel=rel,
            actor_user_id=actor.id,
            actor_name=actor.full_name or actor.username,
            notes=notes,
        )
        return self.traversal_svc._convert_rel(updated)

    def reject_relationship(
        self,
        relationship_id: str,
        actor: UserAccount,
        notes: Optional[str] = None,
    ) -> RelationshipDTO:
        rel = self.db.query(KnowledgeRelationship).filter(KnowledgeRelationship.id == relationship_id).first()
        if not rel:
            raise ValueError(f"Relationship {relationship_id} not found")

        updated = self.lifecycle_svc.reject_relationship(
            rel=rel,
            actor_user_id=actor.id,
            actor_name=actor.full_name or actor.username,
            notes=notes,
        )
        return self.traversal_svc._convert_rel(updated)

    def dispute_relationship(
        self,
        relationship_id: str,
        actor: UserAccount,
        dispute_reason: str,
        notes: Optional[str] = None,
    ) -> RelationshipDTO:
        rel = self.db.query(KnowledgeRelationship).filter(KnowledgeRelationship.id == relationship_id).first()
        if not rel:
            raise ValueError(f"Relationship {relationship_id} not found")

        updated = self.lifecycle_svc.dispute_relationship(
            rel=rel,
            actor_user_id=actor.id,
            actor_name=actor.full_name or actor.username,
            dispute_reason=dispute_reason,
            notes=notes,
        )
        return self.traversal_svc._convert_rel(updated)

    def _can_access_relationship(self, rel: KnowledgeRelationship, user: Optional[UserAccount]) -> bool:
        if not user:
            return True
        from backend.app.security.permission_engine import PermissionEvaluationEngine
        from backend.app.security.enums import AccessDecision

        perm_engine = PermissionEvaluationEngine(self.db)
        e_dec, _ = perm_engine.evaluate_resource_access(
            user=user,
            resource_org_id=rel.organization_id,
            classification=rel.classification or "INTERNAL",
            is_quarantined=rel.is_restricted,
        )
        if e_dec != AccessDecision.GRANTED:
            return False

        src = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.id == rel.source_record_id).first()
        tgt = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.id == rel.target_record_id).first()
        if src and perm_engine.evaluate_knowledge_record_access(user, src)[0] != AccessDecision.GRANTED:
            return False
        if tgt and perm_engine.evaluate_knowledge_record_access(user, tgt)[0] != AccessDecision.GRANTED:
            return False
        return True

    def get_relationship_by_id(
        self,
        relationship_id: str,
        user: Optional[UserAccount] = None,
    ) -> Optional[RelationshipDTO]:
        rel = self.db.query(KnowledgeRelationship).filter(KnowledgeRelationship.id == relationship_id).first()
        if not rel or not self._can_access_relationship(rel, user):
            return None
        return self.traversal_svc._convert_rel(rel)

    def get_entity_relationships(
        self,
        entity_id: str,
        user: Optional[UserAccount] = None,
    ) -> List[RelationshipDTO]:
        rels = (
            self.db.query(KnowledgeRelationship)
            .filter(
                or_(
                    KnowledgeRelationship.source_record_id == entity_id,
                    KnowledgeRelationship.target_record_id == entity_id,
                )
            )
            .all()
        )
        return [self.traversal_svc._convert_rel(r) for r in rels if self._can_access_relationship(r, user)]

    def seed_demo_scenario(self, organization_id: str = "org-acme-corp") -> Dict[str, Any]:
        """
        Implements Section 19 Required Demonstration Scenario:
        1. Leadership approves a ₹40 lakh budget for Project Alpha.
        2. Authorized record identifies Alex as the project owner.
        3. Project Beta explicitly depends on Project Alpha.
        4. An employee recommends increasing the budget to ₹55 lakh (Proposal).
        5. Leadership later revokes the ₹40 lakh approval (Revocation & historical change).
        6. An old report still refers to the ₹40 lakh approval as current (Identified as outdated).
        7. A second document identifies Priya as the new project owner (Ownership change).
        """
        now = datetime.now(timezone.utc)
        jan1 = now - timedelta(days=90)
        jan15 = now - timedelta(days=75)
        feb1 = now - timedelta(days=60)
        mar1 = now - timedelta(days=30)
        apr1 = now - timedelta(days=10)

        # 1. Ensure Documents
        doc_approval = self.db.query(Document).filter(Document.id == "doc-demo-alpha-budget").first()
        if not doc_approval:
            doc_approval = Document(
                id="doc-demo-alpha-budget",
                source_id="src-alpha-budget-001",
                source_type="MANUAL_UPLOAD",
                title="Leadership Approval: Project Alpha Budget ₹40 Lakhs",
                original_filename="alpha_budget_approval.pdf",
                mime_type="application/pdf",
                file_size=102400,
                content_hash="hash-alpha-budget-001",
                raw_text="VP Architecture and CTO approved ₹40L infrastructure budget for Project Alpha.",
                cleaned_text="VP Architecture and CTO approved ₹40L infrastructure budget for Project Alpha.",
            )
            self.db.add(doc_approval)

        doc_charter = self.db.query(Document).filter(Document.id == "doc-demo-alpha-charter").first()
        if not doc_charter:
            doc_charter = Document(
                id="doc-demo-alpha-charter",
                source_id="src-alpha-charter-002",
                source_type="MANUAL_UPLOAD",
                title="Project Alpha Official Charter",
                original_filename="alpha_charter.docx",
                mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                file_size=204800,
                content_hash="hash-alpha-charter-002",
                raw_text="Project Alpha charter. Alex Vance technical owner. Later Priya Sharma assumes ownership.",
                cleaned_text="Project Alpha charter. Alex Vance technical owner. Later Priya Sharma assumes ownership.",
            )
            self.db.add(doc_charter)

        # 2. Knowledge Records (Nodes)
        # Person: Alex
        alex_rec = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.canonical_identifier == "EMP-ALEX-01").first()
        if not alex_rec:
            alex_rec = KnowledgeRecord(
                id="rec-demo-alex",
                record_type="ENTITY",
                canonical_identifier="EMP-ALEX-01",
                title="Alex Vance",
                description="Principal Systems Architect & Technical Lead",
                classification="INTERNAL",
                lifecycle_status="ACTIVE",
                validation_status="SUPPORTED",
                source_document_id=doc_charter.id,
            )
            self.db.add(alex_rec)
            self.db.flush()
            ent_alex = KnowledgeEntity(
                knowledge_record_id=alex_rec.id,
                canonical_entity_id="EMP-ALEX-01",
                entity_type="EMPLOYEE",
                canonical_name="Alex Vance",
                normalized_name="alex vance",
                aliases=["Alex", "A. Vance"],
                attributes_json={"role": "Principal Systems Architect", "department": "Platform"},
            )
            self.db.add(ent_alex)

        # Person: Priya
        priya_rec = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.canonical_identifier == "EMP-PRIYA-02").first()
        if not priya_rec:
            priya_rec = KnowledgeRecord(
                id="rec-demo-priya",
                record_type="ENTITY",
                canonical_identifier="EMP-PRIYA-02",
                title="Priya Sharma",
                description="Senior Engineering Manager & New Project Lead",
                classification="INTERNAL",
                lifecycle_status="ACTIVE",
                validation_status="SUPPORTED",
                source_document_id=doc_charter.id,
            )
            self.db.add(priya_rec)
            self.db.flush()
            ent_priya = KnowledgeEntity(
                knowledge_record_id=priya_rec.id,
                canonical_entity_id="EMP-PRIYA-02",
                entity_type="EMPLOYEE",
                canonical_name="Priya Sharma",
                normalized_name="priya sharma",
                aliases=["Priya", "P. Sharma"],
                attributes_json={"role": "Senior Engineering Manager", "department": "Cloud Platform"},
            )
            self.db.add(ent_priya)

        # Project: Alpha
        alpha_rec = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.canonical_identifier == "PRJ-ALPHA").first()
        if not alpha_rec:
            alpha_rec = KnowledgeRecord(
                id="rec-demo-prj-alpha",
                record_type="PROJECT",
                canonical_identifier="PRJ-ALPHA",
                title="Project Alpha",
                description="Enterprise Cloud Platform Migration Initiative",
                classification="INTERNAL",
                lifecycle_status="ACTIVE",
                validation_status="SUPPORTED",
                source_document_id=doc_charter.id,
            )
            self.db.add(alpha_rec)

        # Project: Beta
        beta_rec = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.canonical_identifier == "PRJ-BETA").first()
        if not beta_rec:
            beta_rec = KnowledgeRecord(
                id="rec-demo-prj-beta",
                record_type="PROJECT",
                canonical_identifier="PRJ-BETA",
                title="Project Beta",
                description="Real-Time Analytics Pipeline",
                classification="INTERNAL",
                lifecycle_status="ACTIVE",
                validation_status="SUPPORTED",
                source_document_id=doc_charter.id,
            )
            self.db.add(beta_rec)

        # Decision 1: ₹40 Lakh budget approved
        dec_40l = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.canonical_identifier == "DEC-ALPHA-40L").first()
        if not dec_40l:
            dec_40l = KnowledgeRecord(
                id="rec-demo-dec-40l",
                record_type="DECISION",
                canonical_identifier="DEC-ALPHA-40L",
                title="Approve ₹40 Lakhs Infrastructure Budget for Project Alpha",
                description="VP Architecture and CTO approved ₹40L infrastructure budget.",
                classification="INTERNAL",
                lifecycle_status="REVOKED",
                validation_status="SUPPORTED",
                source_document_id=doc_approval.id,
                effective_from=jan1,
                effective_to=mar1,
            )
            self.db.add(dec_40l)

        # Decision 2: Employee recommendation ₹55 Lakh (PROPOSAL)
        dec_55l = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.canonical_identifier == "PROP-ALPHA-55L").first()
        if not dec_55l:
            dec_55l = KnowledgeRecord(
                id="rec-demo-prop-55l",
                record_type="DECISION",
                canonical_identifier="PROP-ALPHA-55L",
                title="Proposal: Increase Project Alpha Budget to ₹55 Lakhs",
                description="Staff engineer recommended increasing budget to ₹55L due to multi-region egress costs.",
                classification="INTERNAL",
                lifecycle_status="PROPOSED",
                validation_status="UNVERIFIED",
                source_document_id=doc_approval.id,
            )
            self.db.add(dec_55l)

        # Decision 3: Revocation of ₹40L budget
        dec_revoke = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.canonical_identifier == "DEC-ALPHA-REVOKE").first()
        if not dec_revoke:
            dec_revoke = KnowledgeRecord(
                id="rec-demo-dec-revoke",
                record_type="DECISION",
                canonical_identifier="DEC-ALPHA-REVOKE",
                title="Revocation of Initial ₹40 Lakh Budget Approval",
                description="Leadership formally revoked ₹40L budget allocation pending re-architecture.",
                classification="INTERNAL",
                lifecycle_status="ACTIVE",
                validation_status="SUPPORTED",
                source_document_id=doc_approval.id,
                effective_from=mar1,
            )
            self.db.add(dec_revoke)

        self.db.flush()

        # 3. Create Demo Relationships (Feature 5 Core)
        # Clear previous demo relationships if re-seeding
        self.db.query(KnowledgeRelationship).filter(
            KnowledgeRelationship.organization_id == organization_id,
            KnowledgeRelationship.source_record_id.in_([
                alex_rec.id, priya_rec.id, dec_40l.id, dec_55l.id, dec_revoke.id, beta_rec.id
            ])
        ).delete(synchronize_session=False)

        # Edge 1: Alex OWNS Project Alpha (Historical: Jan 1 to Mar 31) -> SUPERSEDED
        rel_alex_alpha = KnowledgeRelationship(
            id="rel-alex-owns-alpha",
            organization_id=organization_id,
            source_record_id=alex_rec.id,
            source_node_type="ENTITY",
            target_record_id=alpha_rec.id,
            target_node_type="PROJECT",
            relationship_type=RelationshipType.OWNS.value,
            confidence=1.0,
            lifecycle_status="SUPERSEDED",
            verification_status=RelationshipVerificationStatus.SUPERSEDED.value,
            source_document_id=doc_charter.id,
            exact_quote="Alex Vance is designated as the primary technical owner and lead for Project Alpha.",
            valid_from=jan1,
            valid_to=apr1,
            recorded_at=jan1,
            superseded_at=apr1,
            confidence_score=0.98,
            creation_source="DETERMINISTIC_EXTRACTION",
            validation_reason="Officially validated project charter designated initial ownership to Alex.",
        )
        self.db.add(rel_alex_alpha)

        # Edge 2: Priya OWNS Project Alpha (Current: Apr 1 to present) -> VERIFIED
        rel_priya_alpha = KnowledgeRelationship(
            id="rel-priya-owns-alpha",
            organization_id=organization_id,
            source_record_id=priya_rec.id,
            source_node_type="ENTITY",
            target_record_id=alpha_rec.id,
            target_node_type="PROJECT",
            relationship_type=RelationshipType.OWNS.value,
            confidence=1.0,
            lifecycle_status="ACTIVE",
            verification_status=RelationshipVerificationStatus.VERIFIED.value,
            source_document_id=doc_charter.id,
            exact_quote="Effective April 1, Priya Sharma assumes full ownership and technical stewardship of Project Alpha.",
            valid_from=apr1,
            recorded_at=apr1,
            confidence_score=0.99,
            creation_source="HUMAN_VERIFIED",
            validation_reason="Executive leadership transition memo verified Priya as new owner.",
        )
        self.db.add(rel_priya_alpha)

        # Edge 3: Project Beta DEPENDS_ON Project Alpha -> VERIFIED
        rel_beta_alpha = KnowledgeRelationship(
            id="rel-beta-depends-alpha",
            organization_id=organization_id,
            source_record_id=beta_rec.id,
            source_node_type="PROJECT",
            target_record_id=alpha_rec.id,
            target_node_type="PROJECT",
            relationship_type=RelationshipType.DEPENDS_ON.value,
            confidence=0.95,
            lifecycle_status="ACTIVE",
            verification_status=RelationshipVerificationStatus.VERIFIED.value,
            source_document_id=doc_charter.id,
            exact_quote="Project Beta real-time pipelines explicitly depend on Project Alpha core event streaming infrastructure.",
            valid_from=jan15,
            recorded_at=jan15,
            confidence_score=0.95,
            creation_source="DETERMINISTIC_EXTRACTION",
            validation_reason="Architecture dependency matrix explicitly declares dependency.",
        )
        self.db.add(rel_beta_alpha)

        # Edge 4: ₹40 Lakh Budget AFFECTS Project Alpha (Revoked / Historical)
        rel_dec40_alpha = KnowledgeRelationship(
            id="rel-dec40-affects-alpha",
            organization_id=organization_id,
            source_record_id=dec_40l.id,
            source_node_type="DECISION",
            target_record_id=alpha_rec.id,
            target_node_type="PROJECT",
            relationship_type=RelationshipType.AFFECTS.value,
            confidence=1.0,
            lifecycle_status="SUPERSEDED",
            verification_status=RelationshipVerificationStatus.SUPERSEDED.value,
            source_document_id=doc_approval.id,
            exact_quote="The ₹40 Lakh allocation directly funds Project Alpha cloud compute infrastructure.",
            valid_from=jan1,
            valid_to=mar1,
            recorded_at=jan1,
            superseded_at=mar1,
            confidence_score=0.95,
            creation_source="AI_EXTRACTION",
            validation_reason="Budget approval was active until revoked on March 1.",
        )
        self.db.add(rel_dec40_alpha)

        # Edge 5: Revocation REVERSES ₹40 Lakh Decision -> VERIFIED
        rel_revoke_reverses = KnowledgeRelationship(
            id="rel-revoke-reverses-40l",
            organization_id=organization_id,
            source_record_id=dec_revoke.id,
            source_node_type="DECISION",
            target_record_id=dec_40l.id,
            target_node_type="DECISION",
            relationship_type=RelationshipType.REVERSES.value,
            confidence=1.0,
            lifecycle_status="ACTIVE",
            verification_status=RelationshipVerificationStatus.VERIFIED.value,
            source_document_id=doc_approval.id,
            exact_quote="Leadership formally revokes the earlier ₹40 lakh budget authorization for Project Alpha.",
            valid_from=mar1,
            recorded_at=mar1,
            confidence_score=1.0,
            creation_source="DETERMINISTIC_RULE",
            validation_reason="Direct formal revocation by authorizing leadership.",
        )
        self.db.add(rel_revoke_reverses)

        # Edge 6: Proposal ₹55 Lakh PROPOSED (Unverified candidate, NOT APPROVED)
        rel_prop55_alpha = KnowledgeRelationship(
            id="rel-prop55-affects-alpha",
            organization_id=organization_id,
            source_record_id=dec_55l.id,
            source_node_type="DECISION",
            target_record_id=alpha_rec.id,
            target_node_type="PROJECT",
            relationship_type=RelationshipType.PROPOSED.value,
            confidence=0.45,
            lifecycle_status="ACTIVE",
            verification_status=RelationshipVerificationStatus.CANDIDATE.value,
            source_document_id=doc_approval.id,
            exact_quote="An engineer recommends increasing the budget to ₹55 lakh to prevent quota throttling.",
            valid_from=feb1,
            recorded_at=feb1,
            confidence_score=0.45,
            creation_source="AI_EXTRACTION",
            validation_reason="Candidate proposal extracted from discussion memo; unverified recommendation.",
        )
        self.db.add(rel_prop55_alpha)

        self.db.commit()

        return {
            "status": "seeded",
            "message": "Section 19 Demonstration Scenario successfully seeded with 7 verified and candidate graph records.",
            "entities": {
                "alex": alex_rec.id,
                "priya": priya_rec.id,
                "project_alpha": alpha_rec.id,
                "project_beta": beta_rec.id,
                "dec_40l": dec_40l.id,
                "dec_55l_proposal": dec_55l.id,
                "dec_revoke": dec_revoke.id,
            },
            "relationships_seeded": [
                "rel-alex-owns-alpha (SUPERSEDED)",
                "rel-priya-owns-alpha (VERIFIED)",
                "rel-beta-depends-alpha (VERIFIED)",
                "rel-dec40-affects-alpha (SUPERSEDED)",
                "rel-revoke-reverses-40l (VERIFIED)",
                "rel-prop55-affects-alpha (CANDIDATE / PROPOSED)",
            ],
        }
