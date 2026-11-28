import uuid
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session

from backend.app.models.normalization import (
    CanonicalDecision,
    DecisionGroupMember,
)
from backend.app.normalization.enums import DecisionResolutionStatus
from backend.app.normalization.common import normalize_text, compute_string_similarity
from backend.app.normalization.provenance.provenance_manager import ProvenanceManager


class DecisionIdentityResolver:
    """
    Groups and links decisions across organizational records.
    Tracks stated statuses (PROPOSED, APPROVED_AS_STATED, REVERSED, etc.)
    and maintains decision lineage via previous_decision_id without asserting objective validity.
    """

    def __init__(self, db: Session, provenance_mgr: Optional[ProvenanceManager] = None):
        self.db = db
        self.provenance_mgr = provenance_mgr or ProvenanceManager(db)

    def resolve_decision(
        self,
        decision_text: str,
        title: Optional[str] = None,
        maker_entity_id: Optional[str] = None,
        stated_status: str = "APPROVED_AS_STATED",
        scope: Optional[str] = None,
        document_id: str = "",
        extracted_decision_id: Optional[str] = None,
        chunk_id: Optional[str] = None,
        source_id: Optional[str] = None,
        raw_quote: Optional[str] = None,
        char_start: Optional[int] = None,
        char_end: Optional[int] = None,
        classification: str = "INTERNAL",
    ) -> Tuple[CanonicalDecision, bool, Optional[CanonicalDecision]]:
        """
        Returns (canonical_decision, is_new, previous_decision_if_superseded).
        """
        eff_title = title or decision_text[:60].strip()
        norm_title = normalize_text(eff_title)
        lower_text = decision_text.lower()

        is_reversal = any(kw in lower_text for kw in ["reverse", "reversed", "reversal", "supersede", "replaces", "repeal"]) or stated_status in ["REVERSED", "SUPERSEDED_STATED"]

        existing_decisions = self.db.query(CanonicalDecision).all()
        matched_decision = None
        highest_score = 0.0

        for d in existing_decisions:
            score = compute_string_similarity(norm_title, d.title)
            if score > highest_score:
                highest_score = score
                matched_decision = d

        if matched_decision and highest_score >= 0.85:
            if is_reversal:
                # This decision evolves or reverses the matched decision!
                new_decision = CanonicalDecision(
                    id=f"decision_{uuid.uuid4().hex[:12]}",
                    title=eff_title,
                    canonical_decision_text=decision_text,
                    maker_entity_id=maker_entity_id or matched_decision.maker_entity_id,
                    stated_status="REVERSED" if "reverse" in lower_text else "SUPERSEDED_STATED",
                    scope=scope or matched_decision.scope,
                    resolution_status=DecisionResolutionStatus.CANONICAL.value,
                    previous_decision_id=matched_decision.id,
                    classification=classification,
                )
                self.db.add(new_decision)
                self.db.flush()

                if extracted_decision_id:
                    self.db.add(DecisionGroupMember(
                        canonical_decision_id=new_decision.id,
                        extracted_decision_id=extracted_decision_id,
                        document_id=document_id,
                        is_primary=True,
                    ))
                self.provenance_mgr.record_provenance(
                    target_id=new_decision.id,
                    target_type="DECISION",
                    document_id=document_id,
                    chunk_id=chunk_id,
                    source_id=source_id,
                    raw_quote=raw_quote,
                    char_start=char_start,
                    char_end=char_end,
                )
                return new_decision, True, matched_decision

            # Deduplicate into existing canonical decision
            if extracted_decision_id:
                self.db.add(DecisionGroupMember(
                    canonical_decision_id=matched_decision.id,
                    extracted_decision_id=extracted_decision_id,
                    document_id=document_id,
                    is_primary=False,
                ))
            self.provenance_mgr.record_provenance(
                target_id=matched_decision.id,
                target_type="DECISION",
                document_id=document_id,
                chunk_id=chunk_id,
                source_id=source_id,
                raw_quote=raw_quote,
                char_start=char_start,
                char_end=char_end,
            )
            return matched_decision, False, None

        # Create new CanonicalDecision
        new_decision = CanonicalDecision(
            id=f"decision_{uuid.uuid4().hex[:12]}",
            title=eff_title,
            canonical_decision_text=decision_text,
            maker_entity_id=maker_entity_id,
            stated_status=stated_status,
            scope=scope,
            resolution_status=DecisionResolutionStatus.CANONICAL.value,
            classification=classification,
        )
        self.db.add(new_decision)
        self.db.flush()

        if extracted_decision_id:
            self.db.add(DecisionGroupMember(
                canonical_decision_id=new_decision.id,
                extracted_decision_id=extracted_decision_id,
                document_id=document_id,
                is_primary=True,
            ))

        self.provenance_mgr.record_provenance(
            target_id=new_decision.id,
            target_type="DECISION",
            document_id=document_id,
            chunk_id=chunk_id,
            source_id=source_id,
            raw_quote=raw_quote,
            char_start=char_start,
            char_end=char_end,
        )

        return new_decision, True, None
