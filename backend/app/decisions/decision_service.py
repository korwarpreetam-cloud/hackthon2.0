import uuid
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, desc, asc

from backend.app.models.normalization import CanonicalDecision
from backend.app.models.decision_history import DecisionHistory
from backend.app.models.context import Employee, Project
from backend.app.models.document import Document, DocumentChunk
from backend.app.models.validation import EvidenceVerification
from backend.app.models.knowledge_store import KnowledgeRecord, KnowledgeEvidenceLink, KnowledgeConflict
from backend.app.knowledge_store.access.knowledge_access_service import KnowledgeAccessService
from backend.app.decisions.enums import (
    DecisionLifecycleStatus,
    AuthorityValidationOutcome,
    EvidenceClassification,
)
from backend.app.decisions.schemas import (
    DecisionCreateDTO,
    DecisionUpdateDTO,
    DecisionTransitionRequestDTO,
    DecisionReviewRequestDTO,
    DecisionEvidenceItemDTO,
    DecisionHistoryItemDTO,
    DecisionDetailResponseDTO,
    DecisionListItemDTO,
    DecisionDashboardMetricsDTO,
    RelatedDecisionDTO,
)
from backend.app.decisions.authority_service import DecisionAuthorityService
from backend.app.decisions.lifecycle_service import DecisionLifecycleService, InvalidTransitionError


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class DecisionNotFoundError(Exception):
    pass


class DecisionSecurityError(Exception):
    pass


class DecisionManagementService:
    """
    Central Decision Management and Lifecycle Orchestrator:
    Handles decision creation, authority verification, state transitions,
    evidence tracking, audit history, and RBAC authorization.
    """

    def __init__(self, db: Session):
        self.db = db
        self.access_service = KnowledgeAccessService(db)
        self.authority_service = DecisionAuthorityService(db)
        self.lifecycle_service = DecisionLifecycleService(db)

    def list_decisions(
        self,
        project_id: Optional[str] = None,
        department: Optional[str] = None,
        status: Optional[str] = None,
        authority_status: Optional[str] = None,
        search_query: Optional[str] = None,
        caller_role: str = "INTERNAL_USER",
        skip: int = 0,
        limit: int = 50,
    ) -> List[DecisionListItemDTO]:
        allowed_classes = self.access_service.get_allowed_classifications(caller_role)

        q = self.db.query(CanonicalDecision).filter(
            CanonicalDecision.classification.in_(allowed_classes)
        )

        if project_id:
            q = q.filter(CanonicalDecision.project_id == project_id)
        if department:
            q = q.filter(CanonicalDecision.department == department)
        if status:
            q = q.filter(CanonicalDecision.decision_status == status)
        if authority_status:
            q = q.filter(CanonicalDecision.authority_status == authority_status)
        if search_query:
            term = f"%{search_query.strip()}%"
            q = q.filter(
                or_(
                    CanonicalDecision.title.ilike(term),
                    CanonicalDecision.canonical_decision_text.ilike(term),
                )
            )

        decisions = q.order_by(desc(CanonicalDecision.created_at)).offset(skip).limit(limit).all()

        # Build project & employee lookup maps
        prj_ids = [d.project_id for d in decisions if d.project_id]
        prjs = {p.id: p.canonical_name for p in self.db.query(Project).filter(Project.id.in_(prj_ids)).all()} if prj_ids else {}

        emp_ids = [d.approver_id for d in decisions if d.approver_id] + [d.maker_entity_id for d in decisions if d.maker_entity_id]
        emps = {e.id: e.canonical_name for e in self.db.query(Employee).filter(Employee.id.in_(emp_ids)).all()} if emp_ids else {}

        items: List[DecisionListItemDTO] = []
        for d in decisions:
            items.append(
                DecisionListItemDTO(
                    id=d.id,
                    title=d.title,
                    category=d.category or "GENERAL",
                    project_id=d.project_id,
                    project_name=prjs.get(d.project_id) if d.project_id else None,
                    department=d.department,
                    decision_maker_id=d.maker_entity_id,
                    decision_maker_name=emps.get(d.maker_entity_id),
                    approver_id=d.approver_id,
                    approver_name=emps.get(d.approver_id),
                    authority_status=d.authority_status,
                    decision_status=d.decision_status,
                    proposed_amount=d.proposed_amount,
                    approved_amount=d.approved_amount,
                    currency=d.currency or "INR",
                    effective_date=d.effective_date or d.decided_date,
                    last_updated=d.updated_at,
                    evidence_status=d.evidence_status,
                    confidence_status=d.confidence_status,
                    has_conflicting_evidence=len(d.contradicting_evidence_ids or []) > 0,
                    evidence_count=len(d.supporting_evidence_ids or []),
                )
            )

        return items

    def get_decision_detail(
        self,
        decision_id: str,
        caller_role: str = "INTERNAL_USER",
    ) -> DecisionDetailResponseDTO:
        allowed_classes = self.access_service.get_allowed_classifications(caller_role)

        d = self.db.query(CanonicalDecision).filter(CanonicalDecision.id == decision_id).first()
        if not d:
            raise DecisionNotFoundError(f"Decision '{decision_id}' not found.")

        if d.classification not in allowed_classes:
            raise DecisionSecurityError(f"Access denied to restricted decision '{decision_id}'.")

        # Project & Employee details
        prj_name = None
        if d.project_id:
            prj = self.db.query(Project).filter(Project.id == d.project_id).first()
            if prj:
                prj_name = prj.canonical_name

        approver_name = None
        if d.approver_id:
            emp = self.db.query(Employee).filter(Employee.id == d.approver_id).first()
            if emp:
                approver_name = emp.canonical_name

        maker_name = None
        if d.maker_entity_id:
            m = self.db.query(Employee).filter(Employee.id == d.maker_entity_id).first()
            if m:
                maker_name = m.canonical_name

        # History audit events
        history_events = (
            self.db.query(DecisionHistory)
            .filter(DecisionHistory.decision_id == d.id)
            .order_by(asc(DecisionHistory.created_at))
            .all()
        )
        history_dtos = [
            DecisionHistoryItemDTO(
                id=h.id,
                decision_id=h.decision_id,
                previous_status=h.previous_status,
                new_status=h.new_status,
                transition_reason=h.transition_reason,
                actor_id=h.actor_id,
                actor_role=h.actor_role,
                authority_status=h.authority_status,
                evidence_id=h.evidence_id,
                source_document_id=h.source_document_id,
                created_at=h.created_at,
                metadata=h.metadata_json or {},
            )
            for h in history_events
        ]

        # Supporting & Contradicting evidence
        supporting_evidence = self._load_evidence_by_ids(d.supporting_evidence_ids or [])
        if not supporting_evidence:
            supporting_evidence = self._load_decision_evidence(d.id, d.source_document_id)

        contradicting_evidence = self._load_evidence_by_ids(d.contradicting_evidence_ids or [])

        # Authority explanation
        _, auth_exp, _ = self.authority_service.validate_authority(
            approver_id_or_name=d.approver_id,
            department=d.department,
            financial_amount=d.approved_amount or d.proposed_amount,
            project_id=d.project_id,
        )

        return DecisionDetailResponseDTO(
            id=d.id,
            title=d.title,
            description=d.canonical_decision_text,
            category=d.category or "GENERAL",
            project_id=d.project_id,
            project_name=prj_name,
            department=d.department,
            decision_maker_id=d.maker_entity_id,
            decision_maker_name=maker_name,
            approver_id=d.approver_id,
            approver_name=approver_name,
            authority_status=d.authority_status,
            authority_explanation=auth_exp,
            decision_status=d.decision_status,
            decision_conditions=d.decision_conditions or [],
            proposed_amount=d.proposed_amount,
            approved_amount=d.approved_amount,
            currency=d.currency or "INR",
            effective_date=d.effective_date or d.decided_date,
            revocation_date=d.revocation_date,
            superseded_by_id=d.superseded_by_id,
            previous_decision_id=d.previous_decision_id,
            evidence_status=d.evidence_status,
            confidence_status=d.confidence_status,
            source_document_id=d.source_document_id,
            supporting_evidence=supporting_evidence,
            contradicting_evidence=contradicting_evidence,
            history=history_dtos,
            created_at=d.created_at,
            updated_at=d.updated_at,
        )

    def create_decision(
        self,
        payload: DecisionCreateDTO,
        caller_role: str = "INTERNAL_USER",
        caller_user_id: Optional[str] = None,
    ) -> DecisionDetailResponseDTO:
        # 1. Authority and proposal vs approval evaluation
        ev_quotes = [e.exact_quote for e in payload.evidence] if payload.evidence else []
        if not ev_quotes and payload.description:
            ev_quotes = [payload.description]

        evaluated_status, auth_outcome, auth_exp = self.authority_service.evaluate_decision_status(
            stated_status=payload.decision_status.value,
            evidence_texts=ev_quotes,
            approver_id=payload.approver_id,
            approved_amount=payload.approved_amount,
            department=payload.department,
        )

        # 2. Determine initial lifecycle status
        # If caller requested APPROVED but evidence is only a proposal or recommendation -> FORCE PROPOSED!
        initial_status = evaluated_status
        if payload.decision_status == DecisionLifecycleStatus.PROPOSED:
            initial_status = DecisionLifecycleStatus.PROPOSED
        elif payload.decision_status == DecisionLifecycleStatus.APPROVED and auth_outcome != AuthorityValidationOutcome.AUTHORIZED_APPROVER:
            # Cannot create an approved decision with unverified or unauthorized approver!
            initial_status = DecisionLifecycleStatus.UNDER_REVIEW

        now = utc_now()
        decision_id = f"dec-{uuid.uuid4().hex[:12]}"

        # 3. Create CanonicalDecision record
        decision = CanonicalDecision(
            id=decision_id,
            title=payload.title,
            canonical_decision_text=payload.description,
            category=payload.category or "GENERAL",
            project_id=payload.project_id,
            department=payload.department,
            approver_id=payload.approver_id,
            maker_entity_id=payload.approver_id,
            authority_status=auth_outcome.value,
            decision_status=initial_status.value,
            stated_status=initial_status.value,
            decision_conditions=payload.decision_conditions,
            proposed_amount=payload.proposed_amount,
            approved_amount=payload.approved_amount,
            currency=payload.currency,
            effective_date=payload.effective_date if initial_status == DecisionLifecycleStatus.APPROVED else None,
            decided_date=payload.effective_date or now,
            confidence_status="CONFIDENTLY_SUPPORTED" if auth_outcome == AuthorityValidationOutcome.AUTHORIZED_APPROVER else "REQUIRES_HUMAN_REVIEW",
            evidence_status="SUPPORTED" if ev_quotes else "UNVERIFIED",
            source_document_id=payload.source_document_id,
            supporting_evidence_ids=list(payload.evidence_ids) if getattr(payload, "evidence_ids", None) else [],
            contradicting_evidence_ids=[],
            classification="INTERNAL",
            created_at=now,
            updated_at=now,
        )

        self.db.add(decision)
        self.db.commit()
        self.db.refresh(decision)

        # 4. Log initial history audit event
        self.lifecycle_service.execute_transition(
            decision=decision,
            target_status=initial_status,
            transition_reason=getattr(payload, "initial_reason", None) or f"Initial decision record registered. {auth_exp}",
            actor_id=getattr(payload, "actor_id", None) or caller_user_id,
            actor_role=caller_role,
            authority_status=auth_outcome.value,
            source_document_id=payload.source_document_id,
            is_initial=True,
        )

        return self.get_decision_detail(decision.id, caller_role=caller_role)

    def transition_decision(
        self,
        decision_id: str,
        payload: DecisionTransitionRequestDTO,
        caller_role: str = "INTERNAL_USER",
        caller_user_id: Optional[str] = None,
    ) -> DecisionDetailResponseDTO:
        allowed_classes = self.access_service.get_allowed_classifications(caller_role)

        decision = self.db.query(CanonicalDecision).filter(CanonicalDecision.id == decision_id).first()
        if not decision:
            raise DecisionNotFoundError(f"Decision '{decision_id}' not found.")

        if decision.classification not in allowed_classes:
            raise DecisionSecurityError(f"Access denied to restricted decision '{decision_id}'.")

        # Update optional metadata if provided in transition payload
        if payload.approver_id:
            decision.approver_id = payload.approver_id
        if payload.approved_amount is not None:
            decision.approved_amount = payload.approved_amount
        if payload.conditions is not None:
            decision.decision_conditions = payload.conditions
        if payload.currency is not None:
            decision.currency = payload.currency
        if payload.superseded_by_id is not None:
            decision.superseded_by_id = payload.superseded_by_id
        if payload.target_status == DecisionLifecycleStatus.REVOKED:
            decision.revocation_date = utc_now()

        # Verify authority before transitioning to APPROVED
        auth_status = decision.authority_status
        if payload.target_status == DecisionLifecycleStatus.APPROVED:
            auth_outcome, auth_exp, _ = self.authority_service.validate_authority(
                approver_id_or_name=decision.approver_id,
                department=decision.department,
                financial_amount=decision.approved_amount or decision.proposed_amount,
                project_id=decision.project_id,
            )
            if auth_outcome != AuthorityValidationOutcome.AUTHORIZED_APPROVER:
                raise InvalidTransitionError(
                    f"Cannot approve decision: Approver authority is {auth_outcome.value} ({auth_exp})."
                )
            auth_status = auth_outcome.value
            decision.authority_status = auth_status

        # Execute transition via LifecycleService
        self.lifecycle_service.execute_transition(
            decision=decision,
            target_status=payload.target_status,
            transition_reason=payload.transition_reason or payload.reason or f"Transitioned to {payload.target_status.value}",
            actor_id=payload.actor_id or caller_user_id,
            actor_role=payload.actor_role or caller_role,
            authority_status=auth_status,
            evidence_id=payload.evidence_id,
            source_document_id=payload.source_document_id,
            superseded_by_id=payload.superseded_by_id,
            metadata_json={"conditions": payload.conditions} if payload.conditions else None,
        )

        return self.get_decision_detail(decision.id, caller_role=caller_role)

    transition_decision_lifecycle = transition_decision

    def review_decision(
        self,
        decision_id: str,
        payload: DecisionReviewRequestDTO,
        caller_role: str = "INTERNAL_USER",
        caller_user_id: Optional[str] = None,
    ) -> DecisionDetailResponseDTO:
        allowed_classes = self.access_service.get_allowed_classifications(caller_role)

        decision = self.db.query(CanonicalDecision).filter(CanonicalDecision.id == decision_id).first()
        if not decision:
            raise DecisionNotFoundError(f"Decision '{decision_id}' not found.")

        if decision.classification not in allowed_classes:
            raise DecisionSecurityError(f"Access denied to restricted decision '{decision_id}'.")

        action = payload.review_action or payload.action or "CONFIRM"

        if action == "CONFIRM":
            target = payload.target_status or DecisionLifecycleStatus.APPROVED
            if payload.override_authority:
                decision.authority_status = AuthorityValidationOutcome.AUTHORIZED_APPROVER.value
                decision.decision_status = target.value
                decision.stated_status = target.value
                decision.confidence_status = "CONFIDENTLY_SUPPORTED"
                if not decision.approver_id and payload.reviewer_id:
                    decision.approver_id = payload.reviewer_id
                self.db.commit()

                # Record directly in history
                self.lifecycle_service.execute_transition(
                    decision=decision,
                    target_status=target,
                    transition_reason=f"Human review confirmed: {payload.reviewer_comments or payload.reason}",
                    actor_id=payload.reviewer_id or caller_user_id,
                    actor_role=caller_role,
                    authority_status=AuthorityValidationOutcome.AUTHORIZED_APPROVER.value,
                )
                return self.get_decision_detail(decision.id, caller_role=caller_role)

            return self.transition_decision(
                decision_id=decision.id,
                payload=DecisionTransitionRequestDTO(
                    target_status=target,
                    transition_reason=f"Human review confirmed: {payload.reviewer_comments or payload.reason}",
                    actor_id=payload.reviewer_id or caller_user_id,
                    actor_role=caller_role,
                ),
                caller_role=caller_role,
                caller_user_id=caller_user_id,
            )

        elif action == "REJECT":
            return self.transition_decision(
                decision_id=decision.id,
                payload=DecisionTransitionRequestDTO(
                    target_status=DecisionLifecycleStatus.REJECTED,
                    transition_reason=f"Human review rejected: {payload.reviewer_comments or payload.reason}",
                    actor_id=payload.reviewer_id or caller_user_id,
                    actor_role=caller_role,
                ),
                caller_role=caller_role,
                caller_user_id=caller_user_id,
            )

        elif action == "MARK_UNKNOWN_AUTHORITY":
            decision.authority_status = AuthorityValidationOutcome.UNKNOWN_AUTHORITY.value
            decision.confidence_status = "REQUIRES_HUMAN_REVIEW"
            self.db.commit()

            # Record in history
            self.lifecycle_service.execute_transition(
                decision=decision,
                target_status=DecisionLifecycleStatus.UNDER_REVIEW,
                transition_reason=f"Authority marked unknown: {payload.reviewer_comments or payload.reason}",
                actor_id=payload.reviewer_id or caller_user_id,
                actor_role=caller_role,
                authority_status=AuthorityValidationOutcome.UNKNOWN_AUTHORITY.value,
            )
            return self.get_decision_detail(decision.id, caller_role=caller_role)

        elif action == "RESOLVE_CONFLICT":
            decision.confidence_status = "CONFIDENTLY_SUPPORTED"
            self.db.commit()
            return self.get_decision_detail(decision.id, caller_role=caller_role)

        return self.get_decision_detail(decision.id, caller_role=caller_role)

    resolve_human_review = review_decision

    def supersede_decision(
        self,
        old_decision_id: str,
        new_decision_id: str,
        reason: str,
        actor_id: Optional[str] = None,
        actor_role: str = "INTERNAL_USER",
    ) -> DecisionDetailResponseDTO:
        old_dec = self.db.query(CanonicalDecision).filter(CanonicalDecision.id == old_decision_id).first()
        if not old_dec:
            raise DecisionNotFoundError(f"Old decision '{old_decision_id}' not found.")
        new_dec = self.db.query(CanonicalDecision).filter(CanonicalDecision.id == new_decision_id).first()
        if not new_dec:
            raise DecisionNotFoundError(f"New decision '{new_decision_id}' not found.")

        # Cycle detection
        curr = new_dec
        visited = {old_decision_id}
        while curr:
            if curr.id in visited:
                raise ValueError(f"Circular superseding dependency detected between '{old_decision_id}' and '{new_decision_id}'.")
            visited.add(curr.id)
            if curr.superseded_by_id:
                curr = self.db.query(CanonicalDecision).filter(CanonicalDecision.id == curr.superseded_by_id).first()
            else:
                break

        if new_dec.superseded_by_id == old_decision_id:
            raise ValueError(f"Circular superseding dependency detected: '{new_decision_id}' already supersedes '{old_decision_id}'.")

        old_dec.superseded_by_id = new_dec.id
        new_dec.previous_decision_id = old_dec.id

        self.lifecycle_service.execute_transition(
            decision=old_dec,
            target_status=DecisionLifecycleStatus.SUPERSEDED,
            transition_reason=reason,
            actor_id=actor_id,
            actor_role=actor_role,
            superseded_by_id=new_dec.id,
        )
        return self.get_decision_detail(old_dec.id)

    def link_evidence_to_decision(
        self,
        decision_id: str,
        evidence_id: str,
        is_contradicting: bool = False,
    ) -> None:
        d = self.db.query(CanonicalDecision).filter(CanonicalDecision.id == decision_id).first()
        if not d:
            raise DecisionNotFoundError(f"Decision '{decision_id}' not found.")

        if is_contradicting:
            c_ids = list(d.contradicting_evidence_ids or [])
            if evidence_id not in c_ids:
                c_ids.append(evidence_id)
                d.contradicting_evidence_ids = c_ids
        else:
            s_ids = list(d.supporting_evidence_ids or [])
            if evidence_id not in s_ids:
                s_ids.append(evidence_id)
                d.supporting_evidence_ids = s_ids

        self.db.commit()

    def _load_evidence_by_ids(self, evidence_ids: List[str]) -> List[DecisionEvidenceItemDTO]:
        if not evidence_ids:
            return []
        items: List[DecisionEvidenceItemDTO] = []
        ev_verifs = (
            self.db.query(EvidenceVerification, Document)
            .outerjoin(Document, EvidenceVerification.source_document_id == Document.id)
            .filter(
                or_(
                    EvidenceVerification.id.in_(evidence_ids),
                    EvidenceVerification.evidence_id.in_(evidence_ids),
                )
            )
            .all()
        )
        for ev, doc in ev_verifs:
            doc_id = doc.id if doc else ev.source_document_id
            doc_name = (doc.title if hasattr(doc, "title") else getattr(doc, "name", doc_id)) if doc else doc_id
            items.append(
                DecisionEvidenceItemDTO(
                    evidence_id=ev.evidence_id or ev.id,
                    source_document_id=doc_id,
                    source_document_name=doc_name,
                    source_chunk_id=ev.source_chunk_id,
                    exact_quote=ev.quoted_text,
                    evidence_classification=self.authority_service.classify_evidence_statement(ev.quoted_text),
                    validation_status=ev.verification_status,
                )
            )
        ev_links = (
            self.db.query(KnowledgeEvidenceLink, Document)
            .outerjoin(Document, KnowledgeEvidenceLink.source_document_id == Document.id)
            .filter(
                or_(
                    KnowledgeEvidenceLink.id.in_(evidence_ids),
                    KnowledgeEvidenceLink.evidence_id.in_(evidence_ids),
                )
            )
            .all()
        )
        for ev, doc in ev_links:
            doc_id = doc.id if doc else ev.source_document_id
            doc_name = (doc.title if hasattr(doc, "title") else getattr(doc, "name", doc_id)) if doc else doc_id
            items.append(
                DecisionEvidenceItemDTO(
                    evidence_id=ev.evidence_id or ev.id,
                    source_document_id=doc_id,
                    source_document_name=doc_name,
                    source_chunk_id=ev.source_chunk_id,
                    exact_quote=ev.quoted_text,
                    evidence_classification=self.authority_service.classify_evidence_statement(ev.quoted_text),
                    validation_status=ev.verification_status,
                )
            )
        return items

    def get_decision_history(
        self,
        decision_id: str,
        caller_role: str = "INTERNAL_USER",
    ) -> List[DecisionHistoryItemDTO]:
        detail = self.get_decision_detail(decision_id, caller_role=caller_role)
        return detail.history

    def get_decision_evidence(
        self,
        decision_id: str,
        caller_role: str = "INTERNAL_USER",
    ) -> List[DecisionEvidenceItemDTO]:
        detail = self.get_decision_detail(decision_id, caller_role=caller_role)
        return detail.supporting_evidence

    def get_related_decisions(
        self,
        decision_id: str,
        caller_role: str = "INTERNAL_USER",
    ) -> List[RelatedDecisionDTO]:
        detail = self.get_decision_detail(decision_id, caller_role=caller_role)
        related: List[RelatedDecisionDTO] = []

        # 1. Superseded / Superseding decisions
        if detail.superseded_by_id:
            s = self.db.query(CanonicalDecision).filter(CanonicalDecision.id == detail.superseded_by_id).first()
            if s:
                related.append(RelatedDecisionDTO(
                    decision_id=s.id,
                    title=s.title,
                    relationship_type="SUPERSEDED_BY",
                    decision_status=s.decision_status,
                    effective_date=s.effective_date,
                ))

        if detail.previous_decision_id:
            p = self.db.query(CanonicalDecision).filter(CanonicalDecision.id == detail.previous_decision_id).first()
            if p:
                related.append(RelatedDecisionDTO(
                    decision_id=p.id,
                    title=p.title,
                    relationship_type="SUPERSEDES",
                    decision_status=p.decision_status,
                    effective_date=p.effective_date,
                ))

        # 2. Same project decisions
        if detail.project_id:
            same_prj = (
                self.db.query(CanonicalDecision)
                .filter(
                    CanonicalDecision.project_id == detail.project_id,
                    CanonicalDecision.id != decision_id,
                )
                .limit(5)
                .all()
            )
            for d in same_prj:
                related.append(RelatedDecisionDTO(
                    decision_id=d.id,
                    title=d.title,
                    relationship_type="SAME_PROJECT",
                    decision_status=d.decision_status,
                    effective_date=d.effective_date,
                ))

        return related

    def get_project_decisions(
        self,
        project_id: str,
        caller_role: str = "INTERNAL_USER",
    ) -> List[DecisionListItemDTO]:
        return self.list_decisions(project_id=project_id, caller_role=caller_role)

    def get_dashboard_metrics(
        self,
        caller_role: str = "INTERNAL_USER",
    ) -> DecisionDashboardMetricsDTO:
        allowed_classes = self.access_service.get_allowed_classifications(caller_role)
        q = self.db.query(CanonicalDecision).filter(CanonicalDecision.classification.in_(allowed_classes))

        all_decs = q.all()
        total = len(all_decs)

        approved = sum(1 for d in all_decs if d.decision_status == DecisionLifecycleStatus.APPROVED.value)
        proposed = sum(1 for d in all_decs if d.decision_status == DecisionLifecycleStatus.PROPOSED.value)
        under_review = sum(1 for d in all_decs if d.decision_status == DecisionLifecycleStatus.UNDER_REVIEW.value)
        revoked = sum(1 for d in all_decs if d.decision_status == DecisionLifecycleStatus.REVOKED.value)
        cond_appr = sum(1 for d in all_decs if d.decision_status == DecisionLifecycleStatus.CONDITIONALLY_APPROVED.value)
        implemented = sum(1 for d in all_decs if d.decision_status == DecisionLifecycleStatus.IMPLEMENTED.value)
        superseded = sum(1 for d in all_decs if d.decision_status == DecisionLifecycleStatus.SUPERSEDED.value)

        requires_review = sum(1 for d in all_decs if d.authority_status != AuthorityValidationOutcome.AUTHORIZED_APPROVER.value or d.confidence_status == "REQUIRES_HUMAN_REVIEW")
        conflicts = sum(1 for d in all_decs if len(d.contradicting_evidence_ids or []) > 0)

        return DecisionDashboardMetricsDTO(
            total_decisions=total,
            approved_decisions=approved,
            proposed_decisions=proposed,
            under_review_decisions=under_review,
            revoked_decisions=revoked,
            conditionally_approved_decisions=cond_appr,
            implemented_decisions=implemented,
            superseded_decisions=superseded,
            requires_human_review_count=requires_review,
            conflicting_evidence_count=conflicts,
        )

    def _load_decision_evidence(
        self,
        decision_id: str,
        source_doc_id: Optional[str],
    ) -> List[DecisionEvidenceItemDTO]:
        items: List[DecisionEvidenceItemDTO] = []

        # Check KnowledgeEvidenceLink
        ev_links = (
            self.db.query(KnowledgeEvidenceLink, Document)
            .join(Document, KnowledgeEvidenceLink.source_document_id == Document.id)
            .filter(KnowledgeEvidenceLink.knowledge_record_id == decision_id)
            .all()
        )

        for ev, doc in ev_links:
            items.append(
                DecisionEvidenceItemDTO(
                    evidence_id=ev.evidence_id,
                    source_document_id=doc.id,
                    source_document_name=doc.title,
                    source_chunk_id=ev.source_chunk_id,
                    exact_quote=ev.quoted_text,
                    evidence_classification=self.authority_service.classify_evidence_statement(ev.quoted_text),
                    validation_status=ev.verification_status,
                )
            )

        if not items and source_doc_id:
            doc = self.db.query(Document).filter(Document.id == source_doc_id).first()
            if doc:
                chunk = self.db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).first()
                quote_text = chunk.text[:240] if chunk else doc.cleaned_text[:240]
                items.append(
                    DecisionEvidenceItemDTO(
                        evidence_id=f"ev_{doc.id[:8]}",
                        source_document_id=doc.id,
                        source_document_name=doc.title,
                        source_chunk_id=chunk.id if chunk else None,
                        exact_quote=quote_text,
                        evidence_classification=self.authority_service.classify_evidence_statement(quote_text),
                        validation_status="SUPPORTED",
                    )
                )

        return items
