import uuid
from typing import List, Dict, Optional, Tuple, Any
from sqlalchemy.orm import Session
from sqlalchemy import or_

from backend.app.models.normalization import (
    CanonicalEntity,
    EntityResolutionRecord,
    NormalizationReviewQueue,
)
from backend.app.models.context import Employee, Project
from backend.app.normalization.enums import (
    EntityResolutionStatus,
    EntityResolutionMethod,
)
from backend.app.normalization.schemas import (
    CanonicalEntityRecord,
    EntityResolutionOutput,
    ProvenanceLink,
)
from backend.app.normalization.common import normalize_text, compute_string_similarity
from backend.app.normalization.provenance.provenance_manager import ProvenanceManager


class EntityMatcher:
    """
    Normalizes and resolves entity mentions into canonical entities.
    Reuses Layer 2 resolution where available and applies multi-pass matching:
    1. Layer 2 Canonical Link
    2. Exact String Match
    3. Alias Match
    4. Similarity Match (High Confidence)
    5. Ambiguous / Review Flagging (never force-merges uncertain candidates)
    """

    def __init__(self, db: Session, provenance_mgr: Optional[ProvenanceManager] = None):
        self.db = db
        self.provenance_mgr = provenance_mgr or ProvenanceManager(db)

    def resolve_mention(
        self,
        mention_text: str,
        entity_type: str,
        document_id: str,
        chunk_id: Optional[str] = None,
        source_id: Optional[str] = None,
        raw_quote: Optional[str] = None,
        char_start: Optional[int] = None,
        char_end: Optional[int] = None,
        layer2_employee_id: Optional[str] = None,
        layer2_project_id: Optional[str] = None,
        classification: str = "INTERNAL",
    ) -> Tuple[CanonicalEntity, EntityResolutionRecord]:
        clean_text = mention_text.strip()
        norm_text = normalize_text(clean_text)

        # 1. Layer 2 Canonical Link
        if layer2_employee_id:
            emp = self.db.query(Employee).filter(Employee.id == layer2_employee_id).first()
            if emp:
                canonical = self._get_or_create_for_external(
                    canonical_name=emp.canonical_name,
                    entity_type="EMPLOYEE",
                    external_ids={"employee_id": emp.id, "email": emp.email, "code": emp.employee_id},
                    department_id=emp.department,
                    classification=classification,
                    method=EntityResolutionMethod.LAYER2_CANONICAL_LINK,
                )
                res_rec = self._create_resolution_record(
                    canonical.id, clean_text, document_id, chunk_id,
                    EntityResolutionMethod.LAYER2_CANONICAL_LINK, 1.0
                )
                self._record_provenance(canonical.id, document_id, chunk_id, source_id, raw_quote, char_start, char_end)
                return canonical, res_rec

        if layer2_project_id:
            proj = self.db.query(Project).filter(Project.id == layer2_project_id).first()
            if proj:
                canonical = self._get_or_create_for_external(
                    canonical_name=proj.canonical_name,
                    entity_type="PROJECT",
                    external_ids={"project_id": proj.id, "code": proj.project_code},
                    department_id=proj.department,
                    classification=classification,
                    method=EntityResolutionMethod.LAYER2_CANONICAL_LINK,
                )
                res_rec = self._create_resolution_record(
                    canonical.id, clean_text, document_id, chunk_id,
                    EntityResolutionMethod.LAYER2_CANONICAL_LINK, 1.0
                )
                self._record_provenance(canonical.id, document_id, chunk_id, source_id, raw_quote, char_start, char_end)
                return canonical, res_rec

        # 2. Exact Match in Canonical Entities (same entity type)
        existing_entities = self.db.query(CanonicalEntity).filter(
            CanonicalEntity.entity_type == entity_type
        ).all()

        for entity in existing_entities:
            if normalize_text(entity.canonical_name) == norm_text:
                res_rec = self._create_resolution_record(
                    entity.id, clean_text, document_id, chunk_id,
                    EntityResolutionMethod.EXACT_MATCH, 1.0
                )
                self._record_provenance(entity.id, document_id, chunk_id, source_id, raw_quote, char_start, char_end)
                return entity, res_rec

        # 3. Alias Match
        for entity in existing_entities:
            aliases = [normalize_text(a) for a in (entity.aliases or [])]
            if norm_text in aliases:
                res_rec = self._create_resolution_record(
                    entity.id, clean_text, document_id, chunk_id,
                    EntityResolutionMethod.FINGERPRINT_MATCH, 0.95
                )
                self._record_provenance(entity.id, document_id, chunk_id, source_id, raw_quote, char_start, char_end)
                return entity, res_rec

        # 4. Similarity Matching
        candidates = []
        for entity in existing_entities:
            score = compute_string_similarity(clean_text, entity.canonical_name)
            if score >= 0.60:
                candidates.append((entity, score))

        candidates.sort(key=lambda x: x[1], reverse=True)

        if candidates:
            top_entity, top_score = candidates[0]
            if top_score >= 0.88 and (len(candidates) == 1 or top_score - candidates[1][1] >= 0.15):
                # Strong unique match
                if clean_text not in (top_entity.aliases or []):
                    current_aliases = list(top_entity.aliases or [])
                    current_aliases.append(clean_text)
                    top_entity.aliases = current_aliases
                res_rec = self._create_resolution_record(
                    top_entity.id, clean_text, document_id, chunk_id,
                    EntityResolutionMethod.SIMILARITY_THRESHOLD, top_score
                )
                self._record_provenance(top_entity.id, document_id, chunk_id, source_id, raw_quote, char_start, char_end)
                return top_entity, res_rec

            if 0.60 <= top_score < 0.88 or (len(candidates) > 1 and abs(top_score - candidates[1][1]) < 0.15):
                # Ambiguous match! Do NOT merge blindly. Flag for review!
                new_entity = CanonicalEntity(
                    id=f"entity_{uuid.uuid4().hex[:12]}",
                    entity_type=entity_type,
                    canonical_name=clean_text,
                    aliases=[clean_text],
                    resolution_status=EntityResolutionStatus.AMBIGUOUS.value,
                    resolution_method=EntityResolutionMethod.SIMILARITY_THRESHOLD.value,
                    confidence_score=top_score,
                    classification=classification,
                )
                self.db.add(new_entity)
                self.db.flush()

                # Enqueue for review
                review_item = NormalizationReviewQueue(
                    item_type="ENTITY",
                    item_id=new_entity.id,
                    reason=f"Ambiguous match for '{clean_text}' near candidate '{top_entity.canonical_name}' (score {top_score:.2f})",
                    status="PENDING",
                )
                self.db.add(review_item)

                res_rec = self._create_resolution_record(
                    new_entity.id, clean_text, document_id, chunk_id,
                    EntityResolutionMethod.SIMILARITY_THRESHOLD, top_score
                )
                self._record_provenance(new_entity.id, document_id, chunk_id, source_id, raw_quote, char_start, char_end)
                return new_entity, res_rec

        # 5. New Canonical Entity
        new_entity = CanonicalEntity(
            id=f"entity_{uuid.uuid4().hex[:12]}",
            entity_type=entity_type,
            canonical_name=clean_text,
            aliases=[clean_text],
            resolution_status=EntityResolutionStatus.CANONICAL.value,
            resolution_method=EntityResolutionMethod.EXACT_MATCH.value,
            confidence_score=1.0,
            classification=classification,
        )
        self.db.add(new_entity)
        self.db.flush()

        res_rec = self._create_resolution_record(
            new_entity.id, clean_text, document_id, chunk_id,
            EntityResolutionMethod.EXACT_MATCH, 1.0
        )
        self._record_provenance(new_entity.id, document_id, chunk_id, source_id, raw_quote, char_start, char_end)
        return new_entity, res_rec

    def _get_or_create_for_external(
        self,
        canonical_name: str,
        entity_type: str,
        external_ids: Dict[str, Any],
        department_id: Optional[str],
        classification: str,
        method: EntityResolutionMethod,
    ) -> CanonicalEntity:
        # Check if already exists with matching external ID or name
        for entity in self.db.query(CanonicalEntity).filter(CanonicalEntity.entity_type == entity_type).all():
            for k, v in external_ids.items():
                if entity.external_ids and entity.external_ids.get(k) == v:
                    return entity
            if normalize_text(entity.canonical_name) == normalize_text(canonical_name):
                # Update external IDs if missing
                curr = dict(entity.external_ids or {})
                curr.update(external_ids)
                entity.external_ids = curr
                return entity

        new_entity = CanonicalEntity(
            id=f"entity_{uuid.uuid4().hex[:12]}",
            entity_type=entity_type,
            canonical_name=canonical_name,
            aliases=[canonical_name],
            external_ids=external_ids,
            department_id=department_id,
            resolution_status=EntityResolutionStatus.CANONICAL.value,
            resolution_method=method.value,
            confidence_score=1.0,
            classification=classification,
        )
        self.db.add(new_entity)
        self.db.flush()
        return new_entity

    def _create_resolution_record(
        self,
        canonical_id: str,
        mention_text: str,
        document_id: str,
        chunk_id: Optional[str],
        method: EntityResolutionMethod,
        confidence: float,
    ) -> EntityResolutionRecord:
        rec = EntityResolutionRecord(
            canonical_entity_id=canonical_id,
            mention_text=mention_text,
            document_id=document_id,
            chunk_id=chunk_id,
            resolution_method=method.value,
            confidence_score=confidence,
        )
        self.db.add(rec)
        return rec

    def _record_provenance(
        self,
        target_id: str,
        document_id: str,
        chunk_id: Optional[str],
        source_id: Optional[str],
        raw_quote: Optional[str],
        char_start: Optional[int],
        char_end: Optional[int],
    ):
        self.provenance_mgr.record_provenance(
            target_id=target_id,
            target_type="ENTITY",
            document_id=document_id,
            chunk_id=chunk_id,
            source_id=source_id,
            raw_quote=raw_quote,
            char_start=char_start,
            char_end=char_end,
        )
