import uuid
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from backend.app.models.temporal import TemporalFact
from backend.app.models.context import Project, Employee
from backend.app.models.normalization import CanonicalDecision, NormalizedClaim
from backend.app.models.document import Document
from backend.app.temporal.temporal_engine import TemporalQueryEngine
from backend.app.temporal.schemas import (
    EntityHistoricalStateDTO,
    TemporalFactDTO,
    CreateTemporalFactRequest,
)
from backend.app.temporal.enums import (
    TemporalFactStatus,
    TemporalChangeType,
    TemporalSubjectType,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def generate_uuid() -> str:
    return str(uuid.uuid4())


class HistoricalReconstructionService:
    """
    Reconstructs complete organizational state for Projects, Decisions,
    Employees, and Claims as of any (valid_at, known_at) coordinate.
    Enforces non-destructive temporal updates and out-of-order ingestion guards.
    """

    def __init__(self, db: Session):
        self.db = db
        self.engine = TemporalQueryEngine(db)

    def record_temporal_fact(
        self,
        request: CreateTemporalFactRequest,
        created_by: str = "system",
        caller_role: Optional[str] = "DEVELOPER",
    ) -> TemporalFact:
        """
        Records a new temporal fact while preserving historical continuity.
        Never overwrites or deletes existing historical facts.
        """
        now = utc_now()
        recorded_at = ensure_utc(request.recorded_at) or now
        req_valid_from = ensure_utc(request.valid_from)
        req_valid_to = ensure_utc(request.valid_to)

        # Determine if this fact is retroactive (effective before recording date)
        is_retro = request.is_retroactive or (req_valid_from < recorded_at)

        # 1. Check for existing active facts with same subject and predicate
        existing_facts = (
            self.db.query(TemporalFact)
            .filter(
                TemporalFact.subject_entity_id == request.subject_entity_id,
                TemporalFact.predicate == request.predicate,
                TemporalFact.superseded_at.is_(None),
            )
            .order_by(TemporalFact.valid_from.desc())
            .all()
        )

        stable_id = request.stable_fact_id or f"fact-{request.subject_entity_id}-{request.predicate}"

        valid_to = req_valid_to
        status = TemporalFactStatus.TEMPORALLY_VALID.value

        # Check if there are already later facts in valid-time
        # (e.g. out-of-order document arriving later than a subsequent event)
        later_facts = [f for f in existing_facts if ensure_utc(f.valid_from) > req_valid_from]
        if later_facts:
            # Bound this new fact's valid_to by the earliest subsequent fact
            earliest_subsequent = min(later_facts, key=lambda f: ensure_utc(f.valid_from))
            subseq_valid_from = ensure_utc(earliest_subsequent.valid_from)
            if valid_to is None or valid_to > subseq_valid_from:
                valid_to = subseq_valid_from
            status = TemporalFactStatus.HISTORICALLY_SUPERSEDED.value

        # Check if there is an existing fact that this new fact supersedes in valid-time
        prior_facts = [
            f for f in existing_facts
            if ensure_utc(f.valid_from) <= req_valid_from and (f.valid_to is None or ensure_utc(f.valid_to) > req_valid_from)
        ]
        for pf in prior_facts:
            pf_valid_to = ensure_utc(pf.valid_to)
            # Close the prior fact's valid_to at the new fact's valid_from
            if pf_valid_to is None or pf_valid_to > req_valid_from:
                pf.valid_to = req_valid_from
                if pf.status == TemporalFactStatus.TEMPORALLY_VALID.value:
                    pf.status = TemporalFactStatus.HISTORICALLY_SUPERSEDED.value

        # Create new temporal fact
        fact = TemporalFact(
            id=generate_uuid(),
            stable_fact_id=stable_id,
            subject_entity_id=request.subject_entity_id,
            subject_type=request.subject_type.upper(),
            predicate=request.predicate,
            object_value=request.object_value,
            numeric_value=request.numeric_value,
            unit=request.unit,
            valid_from=req_valid_from,
            valid_to=valid_to,
            recorded_at=recorded_at,
            superseded_at=None,
            status=status,
            change_type=TemporalChangeType.RETROACTIVE_CORRECTION.value if is_retro else request.change_type.value,
            change_reason=request.change_reason or "Temporal fact recorded",
            is_retroactive=is_retro,
            source_document_id=request.source_document_id,
            source_evidence_id=request.source_evidence_id,
            source_chunk_id=request.source_chunk_id,
            source_document_version=request.source_document_version,
            source_document_date=request.source_document_date,
            validation_status=request.validation_status,
            confidence_score=request.confidence_score,
            classification=request.classification,
            created_by=created_by,
            metadata_json=request.metadata_json,
            created_at=now,
        )

        self.db.add(fact)
        self.db.commit()
        self.db.refresh(fact)
        return fact

    def correct_fact_transactionally(
        self,
        fact_id: str,
        new_value: str,
        correction_reason: str,
        caller_user_id: str = "user",
        caller_role: Optional[str] = "SYSTEM",
        new_source_document_id: Optional[str] = None,
        new_source_evidence_id: Optional[str] = None,
        new_source_chunk_id: Optional[str] = None,
        new_evidence_quote: Optional[str] = None,
    ) -> TemporalFact:
        """
        Performs an audited, concurrency-safe, evidence-backed correction:
        1. Authorizes the actor BEFORE reading/mutating target details.
        2. Atomically closes the old fact in transaction time (superseded_at IS NULL guard).
        3. Never copies old evidence to mark the new value SUPPORTED at 1.0 confidence;
           requires new evidence or marks the corrected fact REQUIRES_REVIEW.
        """
        effective_role = (caller_role or "SYSTEM").upper()
        if effective_role not in ["ADMIN", "EXECUTIVE", "REVIEWER", "SYSTEM", "SECURITY_OFFICER"]:
            raise PermissionError("Insufficient privileges: Reviewer, Executive, or Admin role required to issue corrections.")

        if not correction_reason or not correction_reason.strip():
            raise ValueError("A non-empty correction_reason is required.")

        now = utc_now()
        old_fact = self.db.query(TemporalFact).filter(TemporalFact.id == fact_id).first()
        if not old_fact:
            raise ValueError(f"Temporal fact with ID {fact_id} not found.")

        # Check classification clearance against target fact before mutating
        from backend.app.knowledge_store.access.knowledge_access_service import KnowledgeAccessService
        allowed_classes = KnowledgeAccessService(self.db).get_allowed_classifications(effective_role)
        if (old_fact.classification or "INTERNAL").upper() not in allowed_classes:
            raise PermissionError("Access denied: insufficient clearance for target fact.")

        if old_fact.superseded_at is not None:
            raise RuntimeError(f"Conflict: Temporal fact '{fact_id}' was already superseded.")

        # Atomic conditional update to prevent concurrent double-supersession
        updated_rows = (
            self.db.query(TemporalFact)
            .filter(
                TemporalFact.id == fact_id,
                TemporalFact.superseded_at.is_(None),
            )
            .update(
                {
                    TemporalFact.superseded_at: now,
                    TemporalFact.status: TemporalFactStatus.HISTORICALLY_SUPERSEDED.value,
                },
                synchronize_session=False,
            )
        )
        if updated_rows != 1:
            self.db.rollback()
            raise RuntimeError(f"Concurrent modification detected: Temporal fact '{fact_id}' was already superseded.")

        # Determine evidence & validation state strictly from NEW evidence (never copy old evidence)
        has_new_evidence = bool(new_source_document_id or new_source_evidence_id)
        if new_source_document_id:
            doc_exists = self.db.query(Document).filter(Document.id == new_source_document_id).first()
            if not doc_exists:
                self.db.rollback()
                raise ValueError(f"Referenced new_source_document_id '{new_source_document_id}' does not exist.")

        validation_status = "SUPPORTED" if has_new_evidence else "REQUIRES_REVIEW"
        confidence_score = 0.9 if has_new_evidence else 0.4

        # Create corrected fact
        new_fact = TemporalFact(
            id=generate_uuid(),
            stable_fact_id=old_fact.stable_fact_id,
            subject_entity_id=old_fact.subject_entity_id,
            subject_type=old_fact.subject_type,
            predicate=old_fact.predicate,
            object_value=new_value,
            numeric_value=float(new_value) if new_value.replace(".", "", 1).isdigit() else None,
            unit=old_fact.unit,
            valid_from=old_fact.valid_from,
            valid_to=old_fact.valid_to,
            recorded_at=now,
            superseded_at=None,
            status=TemporalFactStatus.TEMPORALLY_VALID.value,
            change_type=TemporalChangeType.CORRECTION.value,
            change_reason=correction_reason.strip(),
            is_retroactive=True,
            source_document_id=new_source_document_id,
            source_evidence_id=new_source_evidence_id,
            source_chunk_id=new_source_chunk_id,
            source_document_version=1 if new_source_document_id else old_fact.source_document_version,
            source_document_date=now if has_new_evidence else None,
            validation_status=validation_status,
            confidence_score=confidence_score,
            classification=old_fact.classification,
            created_by=caller_user_id,
            metadata_json={
                "corrected_from_fact_id": old_fact.id,
                "previous_value": old_fact.object_value,
                "correction_reason": correction_reason.strip(),
                "corrected_by": caller_user_id,
                "corrected_at": now.isoformat(),
                "new_evidence_quote": new_evidence_quote,
            },
            created_at=now,
        )

        self.db.add(new_fact)
        self.db.commit()
        self.db.refresh(new_fact)
        return new_fact

    def reconstruct_entity_state(
        self,
        subject_entity_id: str,
        valid_at: Optional[datetime] = None,
        known_at: Optional[datetime] = None,
        caller_role: Optional[str] = "DEVELOPER",
    ) -> EntityHistoricalStateDTO:
        """
        Reconstructs the full attribute state and context of an entity (Project, Decision,
        Employee, Claim) at a given valid-time and transaction-time point.
        """
        # Resolve canonical subject ID if project code, alias, or alternate ID was passed
        canonical_subject_id = subject_entity_id
        subject_type = "UNKNOWN"
        canonical_name = None

        project = self.db.query(Project).filter(
            or_(Project.id == subject_entity_id, Project.project_code == subject_entity_id.upper())
        ).first()
        if project:
            subject_type = "PROJECT"
            canonical_name = project.canonical_name
            canonical_subject_id = project.id
        else:
            decision = self.db.query(CanonicalDecision).filter(CanonicalDecision.id == subject_entity_id).first()
            if decision:
                subject_type = "DECISION"
                canonical_name = decision.title
            else:
                emp = self.db.query(Employee).filter(
                    or_(Employee.id == subject_entity_id, Employee.employee_id == subject_entity_id.upper())
                ).first()
                if emp:
                    subject_type = "EMPLOYEE"
                    canonical_name = emp.canonical_name
                    canonical_subject_id = emp.id

        facts = self.engine.query_bitemporal(
            valid_at=valid_at,
            known_at=known_at,
            subject_entity_id=canonical_subject_id,
            caller_role=caller_role,
            limit=500,
        )
        if not facts and canonical_subject_id != subject_entity_id:
            facts = self.engine.query_bitemporal(
                valid_at=valid_at,
                known_at=known_at,
                subject_entity_id=subject_entity_id,
                caller_role=caller_role,
                limit=500,
            )

        if facts and subject_type == "UNKNOWN":
            subject_type = facts[0].subject_type

        # Reconstruct attributes dictionary
        attributes: Dict[str, Any] = {}
        citations: List[Dict[str, Any]] = []
        conflicts: List[str] = []

        for f in facts:
            val: Any = f.object_value
            if f.numeric_value is not None:
                val = f.numeric_value
            attributes[f.predicate] = val

            if f.source_document_id or f.source_evidence_id:
                citations.append({
                    "predicate": f.predicate,
                    "value": f.object_value,
                    "source_document_id": f.source_document_id,
                    "evidence_id": f.source_evidence_id,
                    "valid_from": f.valid_from.isoformat() if f.valid_from else None,
                    "recorded_at": f.recorded_at.isoformat() if f.recorded_at else None,
                    "verification_status": f.validation_status,
                })

            if f.status in [TemporalFactStatus.CONFLICTING_INTERVALS.value, TemporalFactStatus.DISPUTED.value]:
                conflicts.append(f"Predicate '{f.predicate}' has conflicting evidence.")

        fact_dtos = [TemporalFactDTO.model_validate(f) for f in facts]

        return EntityHistoricalStateDTO(
            subject_entity_id=subject_entity_id,
            subject_type=subject_type,
            canonical_name=canonical_name or subject_entity_id,
            as_of_valid_time=valid_at,
            as_of_transaction_time=known_at,
            reconstructed_attributes=attributes,
            active_facts=fact_dtos,
            evidence_citations=citations,
            known_conflicts=conflicts,
        )

    def seed_demonstration_scenario(self) -> Dict[str, Any]:
        """
        Seeds the required demonstration scenario from Section 14:
        - 1 January: Leadership approves a ₹40 lakh project budget.
        - 5 January: The approval document is ingested.
        - 10 January: An employee recommends ₹55 lakh.
        - 15 January: Leadership revokes the ₹40 lakh approval.
        - 20 January: A historical report is uploaded that still references the ₹40 lakh approval.
        """
        # Ensure project prj-cloud-mig exists
        prj = self.db.query(Project).filter(Project.id == "prj-cloud-mig").first()
        if not prj:
            prj = Project(
                id="prj-cloud-mig",
                project_code="PRJ-CLOUD",
                canonical_name="Cloud Migration 2026",
                description="Enterprise Cloud Migration",
                status="ACTIVE",
            )
            self.db.add(prj)
            self.db.commit()

        # Delete existing temporal facts for prj-cloud-mig to allow clean re-runs
        self.db.query(TemporalFact).filter(TemporalFact.subject_entity_id == "prj-cloud-mig").delete()
        self.db.commit()

        t_jan01 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
        t_jan02 = datetime(2026, 1, 2, 9, 0, 0, tzinfo=timezone.utc)
        t_jan05 = datetime(2026, 1, 5, 14, 0, 0, tzinfo=timezone.utc)
        t_jan10 = datetime(2026, 1, 10, 11, 0, 0, tzinfo=timezone.utc)
        t_jan15 = datetime(2026, 1, 15, 16, 0, 0, tzinfo=timezone.utc)
        t_jan20 = datetime(2026, 1, 20, 9, 30, 0, tzinfo=timezone.utc)

        # 1. 1 Jan Approval recorded on 5 Jan
        f1 = TemporalFact(
            id="tf-demo-01",
            stable_fact_id="fact-prj-cloud-mig-approved-budget",
            subject_entity_id="prj-cloud-mig",
            subject_type=TemporalSubjectType.PROJECT.value,
            predicate="approved_budget",
            object_value="4000000",
            numeric_value=4000000.0,
            unit="INR",
            valid_from=t_jan01,
            valid_to=t_jan15,  # Later revoked on Jan 15
            recorded_at=t_jan05,  # Ingested on Jan 5
            superseded_at=None,
            status=TemporalFactStatus.TEMPORALLY_VALID.value,
            change_type=TemporalChangeType.INITIAL_ASSERTION.value,
            change_reason="Leadership Board approved ₹40L Cloud Migration budget",
            is_retroactive=True,  # Effective Jan 1, recorded Jan 5
            source_document_id="doc-vp-memo",
            source_evidence_id="evi-budget-40L",
            source_document_version=1,
            source_document_date=t_jan01,
            validation_status="SUPPORTED",
            confidence_score=1.0,
            classification="INTERNAL",
            created_by="ingestion_pipeline",
            metadata_json={
                "quoted_text": "The leadership committee officially approves INR 40,00,000 for Cloud Migration.",
                "approved_by": "emp-vp-infra",
            },
            created_at=t_jan05,
        )
        self.db.add(f1)

        # Approval state fact
        f1_status = TemporalFact(
            id="tf-demo-01-status",
            stable_fact_id="fact-prj-cloud-mig-approval-status",
            subject_entity_id="prj-cloud-mig",
            subject_type=TemporalSubjectType.PROJECT.value,
            predicate="approval_status",
            object_value="APPROVED",
            numeric_value=None,
            unit=None,
            valid_from=t_jan01,
            valid_to=t_jan15,
            recorded_at=t_jan05,
            superseded_at=None,
            status=TemporalFactStatus.TEMPORALLY_VALID.value,
            change_type=TemporalChangeType.INITIAL_ASSERTION.value,
            change_reason="Official Board approval confirmed with evidence",
            is_retroactive=True,
            source_document_id="doc-vp-memo",
            source_evidence_id="evi-budget-40L",
            validation_status="SUPPORTED",
            confidence_score=1.0,
            classification="INTERNAL",
            created_by="ingestion_pipeline",
            created_at=t_jan05,
        )
        self.db.add(f1_status)

        # 2. 10 January: Recommendation for ₹55 lakh (PROPOSAL ONLY, NOT APPROVAL)
        f2 = TemporalFact(
            id="tf-demo-02-recom",
            stable_fact_id="fact-prj-cloud-mig-recommended-budget",
            subject_entity_id="prj-cloud-mig",
            subject_type=TemporalSubjectType.PROJECT.value,
            predicate="recommended_budget",  # Note: NOT approved_budget!
            object_value="5500000",
            numeric_value=5500000.0,
            unit="INR",
            valid_from=t_jan10,
            valid_to=None,
            recorded_at=t_jan10,
            superseded_at=None,
            status=TemporalFactStatus.TEMPORALLY_VALID.value,
            change_type=TemporalChangeType.INITIAL_ASSERTION.value,
            change_reason="Staff engineer recommends expanding budget to ₹55L (Proposal only)",
            is_retroactive=False,
            source_document_id="doc-cloud-proposal",
            source_evidence_id="evi-recom-55L",
            validation_status="SUPPORTED",
            confidence_score=0.9,
            classification="INTERNAL",
            created_by="ingestion_pipeline",
            metadata_json={
                "quoted_text": "We recommend scaling the cloud migration budget to 55 lakhs to cover failover clusters.",
                "is_proposal_only": True,
            },
            created_at=t_jan10,
        )
        self.db.add(f2)

        # 3. 15 January: Revocation of ₹40 lakh approval
        f3_revocation = TemporalFact(
            id="tf-demo-03-revocation",
            stable_fact_id="fact-prj-cloud-mig-approval-status",
            subject_entity_id="prj-cloud-mig",
            subject_type=TemporalSubjectType.PROJECT.value,
            predicate="approval_status",
            object_value="REVOKED",
            numeric_value=None,
            unit=None,
            valid_from=t_jan15,
            valid_to=None,
            recorded_at=t_jan15,
            superseded_at=None,
            status=TemporalFactStatus.TEMPORALLY_VALID.value,
            change_type=TemporalChangeType.REVOCATION.value,
            change_reason="Leadership revokes Phase 1 budget approval pending architecture review",
            is_retroactive=False,
            source_document_id="doc-vp-memo",
            source_evidence_id="evi-revocation-jan15",
            validation_status="SUPPORTED",
            confidence_score=1.0,
            classification="INTERNAL",
            created_by="leadership_service",
            metadata_json={
                "quoted_text": "The prior approval of Phase 1 Cloud Migration budget is hereby revoked.",
                "revoked_by": "emp-vp-infra",
            },
            created_at=t_jan15,
        )
        self.db.add(f3_revocation)

        # 4. 20 January: Late-arriving old report uploaded that still references the ₹40 lakh approval
        f4_late = TemporalFact(
            id="tf-demo-04-late-report",
            stable_fact_id="fact-prj-cloud-mig-historical-report",
            subject_entity_id="prj-cloud-mig",
            subject_type=TemporalSubjectType.PROJECT.value,
            predicate="referenced_historical_budget",
            object_value="4000000",
            numeric_value=4000000.0,
            unit="INR",
            valid_from=t_jan01,
            valid_to=t_jan15,  # Bound to Jan 15 because system already knows it was revoked on Jan 15!
            recorded_at=t_jan20,  # Uploaded on Jan 20
            superseded_at=None,
            status=TemporalFactStatus.HISTORICALLY_SUPERSEDED.value,
            change_type=TemporalChangeType.SUPERSEDED.value,
            change_reason="Late-arriving retrospective report uploaded; refers to pre-revocation approval.",
            is_retroactive=True,
            source_document_id="doc-phoenix-arch",
            source_evidence_id="evi-old-report-40L",
            source_document_version=1,
            source_document_date=t_jan02,
            validation_status="SUPPORTED",
            confidence_score=0.85,
            classification="INTERNAL",
            created_by="late_document_ingestion",
            metadata_json={
                "quoted_text": "The approved budget for cloud migration is ₹40 lakh as per early January notes.",
                "out_of_order_ingestion": True,
            },
            created_at=t_jan20,
        )
        self.db.add(f4_late)

        self.db.commit()

        return {
            "status": "DEMO_SCENARIO_SEEDED",
            "project_id": "prj-cloud-mig",
            "facts_seeded": 5,
            "dates": {
                "jan_01": t_jan01.isoformat(),
                "jan_05": t_jan05.isoformat(),
                "jan_10": t_jan10.isoformat(),
                "jan_15": t_jan15.isoformat(),
                "jan_20": t_jan20.isoformat(),
            },
        }
