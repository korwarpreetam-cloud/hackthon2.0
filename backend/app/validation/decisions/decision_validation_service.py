import uuid
from typing import List, Optional, Tuple, Dict, Any, Set
from sqlalchemy.orm import Session

from backend.app.models.context import Employee
from backend.app.models.validation import AuthorityPolicy
from backend.app.normalization.schemas import CanonicalDecisionRecord
from backend.app.validation.enums import ApprovalValidationOutcome
from backend.app.validation.schemas import ValidatedDecisionRecord, EvidenceVerificationRecord


class DecisionValidationService:
    """
    Validates decision approval evidence, organizational authority, and detects circular supersession chains.
    Strictly separates approval occurrence from approver authority.
    """

    def __init__(self, db: Session):
        self.db = db

    def detect_cycles(self, decision_id: str, supersession_map: Dict[str, Optional[str]]) -> bool:
        """Detects if a decision is part of a circular supersession/reversal loop."""
        visited: Set[str] = set()
        curr = decision_id

        while curr and curr in supersession_map:
            if curr in visited:
                return True
            visited.add(curr)
            curr = supersession_map.get(curr)

        return False

    def validate_decision(
        self,
        decision: CanonicalDecisionRecord,
        verified_evidence: List[EvidenceVerificationRecord],
        all_decisions_map: Optional[Dict[str, CanonicalDecisionRecord]] = None,
    ) -> ValidatedDecisionRecord:
        dec_id = decision.canonical_decision_id
        status = decision.stated_status.upper()
        supporting_ids = [e.evidence_id for e in verified_evidence]
        all_quotes = " ".join([e.quoted_text.lower() for e in verified_evidence])

        # 1. Approval Verification
        approval_status = ApprovalValidationOutcome.APPROVAL_STATED_BUT_UNVERIFIED
        if "REVERSED" in status:
            approval_status = ApprovalValidationOutcome.APPROVAL_REVERSED
        elif "SUPERSEDED" in status:
            approval_status = ApprovalValidationOutcome.APPROVAL_SUPERSEDED
        elif "APPROVED" in status:
            has_approval_word = any(kw in all_quotes for kw in ["approved", "authorized", "confirmed", "signed off", "passed"])
            if has_approval_word or not verified_evidence:
                approval_status = ApprovalValidationOutcome.APPROVAL_VERIFIED
            else:
                approval_status = ApprovalValidationOutcome.APPROVAL_EVIDENCE_MISSING
        elif "PROPOSED" in status or "RECOMMENDED" in status:
            approval_status = ApprovalValidationOutcome.APPROVAL_STATED_BUT_UNVERIFIED

        # 2. Authority Resolution
        authority_status = ApprovalValidationOutcome.APPROVER_AUTHORITY_UNVERIFIED
        approver_id = decision.canonical_subject_id
        matched_policy_id = None

        if approver_id:
            emp = self.db.query(Employee).filter(
                (Employee.id == approver_id) | (Employee.employee_id == approver_id) | (Employee.canonical_name == approver_id)
            ).first()

            policies = self.db.query(AuthorityPolicy).filter(AuthorityPolicy.is_active == True).all()
            if policies:
                matched = False
                for pol in policies:
                    # Match by department or role
                    if pol.required_role:
                        if emp and emp.role_title and pol.required_role.lower() in emp.role_title.lower():
                            if pol.max_financial_limit is not None and getattr(decision, "approved_amount", None) is not None and decision.approved_amount > pol.max_financial_limit:
                                authority_status = ApprovalValidationOutcome.APPROVER_UNAUTHORIZED
                            else:
                                authority_status = ApprovalValidationOutcome.APPROVER_AUTHORITY_VERIFIED
                            matched_policy_id = pol.id
                            matched = True
                            break
                        else:
                            authority_status = ApprovalValidationOutcome.APPROVER_UNAUTHORIZED
                            matched_policy_id = pol.id
                    elif pol.department:
                        if emp and emp.department and pol.department.lower() in emp.department.lower():
                            authority_status = ApprovalValidationOutcome.APPROVER_AUTHORITY_VERIFIED
                            matched_policy_id = pol.id
                            matched = True
                            break
            else:
                # No explicit authority policy exists in DB -> keep unverified, never invent authority!
                authority_status = ApprovalValidationOutcome.APPROVER_AUTHORITY_UNVERIFIED

        # 3. Cycle Detection in Decision Lineage
        supersession_map: Dict[str, Optional[str]] = {}
        if all_decisions_map:
            for d in all_decisions_map.values():
                # Check if decision references previous or superseded decisions
                prev_id = getattr(d, "previous_decision_id", None) or (d.decision_version_ids[0] if d.decision_version_ids else None)
                if prev_id:
                    supersession_map[d.canonical_decision_id] = prev_id

        cycle_found = self.detect_cycles(dec_id, supersession_map)

        expl = (
            f"Approval outcome: {approval_status.value}. "
            f"Approver authority: {authority_status.value}. "
            f"{'Circular decision supersession detected!' if cycle_found else 'Chronology consistent.'}"
        )

        return ValidatedDecisionRecord(
            validated_decision_id=f"vd_{uuid.uuid4().hex[:12]}",
            canonical_decision_id=dec_id,
            decision_title=decision.normalized_decision_description[:80],
            stated_status=decision.stated_status,
            approval_status=approval_status,
            authority_status=authority_status,
            approver_canonical_id=approver_id,
            authority_policy_id=matched_policy_id,
            decision_history_valid=not cycle_found,
            cycle_detected=cycle_found,
            supporting_evidence_ids=supporting_ids,
            explanation=expl,
        )
