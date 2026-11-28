import re
from typing import Optional, Tuple, List, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import or_

from backend.app.models.context import Employee
from backend.app.models.validation import AuthorityPolicy
from backend.app.decisions.enums import (
    AuthorityValidationOutcome,
    EvidenceClassification,
    DecisionLifecycleStatus,
)


class DecisionAuthorityService:
    """
    Production-grade Authority Validation and Proposal vs. Approval Engine.
    Ensures recommendations, proposals, and discussions are never mistaken
    for authorized organizational decisions.
    """

    RECOMMENDATION_KEYWORDS = [
        "recommend", "recommends", "recommending", "recommendation",
        "propose", "proposes", "proposing", "proposal",
        "suggest", "suggests", "suggestion",
        "consider", "considering", "consideration",
        "request", "requests", "requesting",
        "advised", "advises", "pitch",
    ]

    APPROVAL_KEYWORDS = [
        "approve", "approves", "approved", "approving", "approval",
        "authorize", "authorizes", "authorized", "authorizing", "authorization",
        "confirm", "confirms", "confirmed", "signed off", "signed-off", "sanctioned",
        "granted approval", "passed by board", "formally approved", "formally approve",
    ]

    REJECTION_KEYWORDS = [
        "reject", "rejects", "rejected", "rejecting", "rejection",
        "deny", "denies", "denied", "denying",
        "decline", "declines", "declined", "declining",
        "disapprove", "disapproves", "disapproved", "turned down",
    ]

    REVOCATION_KEYWORDS = [
        "revoke", "revokes", "revoked", "revoking", "revocation",
        "reverse", "reverses", "reversed", "reversing", "reversal",
        "withdraw", "withdraws", "withdrawn", "withdrawing",
        "cancel", "cancels", "cancelled", "canceling", "cancellation",
        "rescind", "rescinds", "rescinded", "rescinding",
        "repeal", "repeals", "repealed", "nullify", "nullified",
    ]

    IMPLEMENTATION_KEYWORDS = [
        "implemented", "implements", "deployed", "executed",
        "operationalized", "disbursed", "spent", "rolled out",
    ]

    def __init__(self, db: Session):
        self.db = db

    @classmethod
    def classify_evidence_text(cls, text: str) -> EvidenceClassification:
        """Convenience classmethod for text classification."""
        instance = cls(None)  # No db needed for classification
        return instance.classify_evidence_statement(text)

    @classmethod
    def validate_decision_authority(
        cls,
        db: Session,
        approver_id: Optional[str],
        decision_category: Optional[str] = None,
        department: Optional[str] = None,
        amount: Optional[float] = None,
        project_id: Optional[str] = None,
    ) -> Tuple[AuthorityValidationOutcome, str, Optional[str]]:
        """Convenience classmethod for authority validation."""
        instance = cls(db)
        return instance.validate_authority(
            approver_id_or_name=approver_id,
            department=department,
            financial_amount=amount,
            project_id=project_id,
        )

    def classify_evidence_statement(self, text: str) -> EvidenceClassification:
        t = text.lower()

        # 1. Revocation has top precedence (e.g. "Previous approval is revoked")
        if any(w in t for w in self.REVOCATION_KEYWORDS):
            return EvidenceClassification.REVOCATION_EVIDENCE

        # 2. Rejection
        if any(w in t for w in self.REJECTION_KEYWORDS):
            return EvidenceClassification.REJECTION_EVIDENCE

        # 3. Recommendation / Proposal (e.g. "I recommend approval of 55L")
        # Critical rule: "recommend approval" or "request approval" is a PROPOSAL, NOT an approval!
        if any(w in t for w in self.RECOMMENDATION_KEYWORDS):
            return EvidenceClassification.PROPOSAL_EVIDENCE

        # 4. Explicit Approval (e.g. "Leadership approved 40L")
        if any(w in t for w in self.APPROVAL_KEYWORDS):
            return EvidenceClassification.APPROVAL_EVIDENCE

        # 5. Implementation (e.g. "We have deployed the approved budget")
        if any(w in t for w in self.IMPLEMENTATION_KEYWORDS):
            return EvidenceClassification.IMPLEMENTATION_EVIDENCE

        # Default: Contextual discussion
        return EvidenceClassification.CONTEXTUAL_EVIDENCE

    def validate_authority(
        self,
        approver_id_or_name: Optional[str],
        department: Optional[str] = None,
        financial_amount: Optional[float] = None,
        project_id: Optional[str] = None,
    ) -> Tuple[AuthorityValidationOutcome, str, Optional[str]]:
        """
        Validates whether the decision maker had the required organizational authority.
        Returns: (Outcome, Explanation, MatchedPolicyId)
        Never invents policies; returns UNKNOWN_AUTHORITY if policy or employee is unevidenced.
        """
        if not approver_id_or_name:
            return (
                AuthorityValidationOutcome.UNKNOWN_AUTHORITY,
                "No decision maker or approver identity provided in evidence.",
                None,
            )

        # 1. Find employee record
        emp = (
            self.db.query(Employee)
            .filter(
                or_(
                    Employee.id == approver_id_or_name,
                    Employee.employee_id == approver_id_or_name,
                    Employee.canonical_name == approver_id_or_name,
                    Employee.email == approver_id_or_name,
                )
            )
            .first()
        )

        # 2. Query applicable authority policies
        policies = self.db.query(AuthorityPolicy).filter(AuthorityPolicy.is_active == True).all()
        if not policies:
            return (
                AuthorityValidationOutcome.UNKNOWN_AUTHORITY,
                "No active organizational authority policies configured. Human review required.",
                None,
            )

        if not emp:
            # Special check for generic authoritative entities like "Board", "Executive Committee", "Leadership"
            clean_name = approver_id_or_name.lower()
            if any(term in clean_name for term in ["board", "committee", "leadership", "executive team", "c-suite"]):
                # Check for board or executive policy
                for pol in policies:
                    if pol.required_role and any(r in pol.required_role.lower() for r in ["board", "executive", "director", "leadership"]):
                        return (
                            AuthorityValidationOutcome.AUTHORIZED_APPROVER,
                            f"Authorized by collective governance body '{approver_id_or_name}' under policy '{pol.policy_name}'.",
                            pol.id,
                        )

            return (
                AuthorityValidationOutcome.UNKNOWN_AUTHORITY,
                f"Approver '{approver_id_or_name}' not resolved to an authoritative organizational employee record.",
                None,
            )

        # 3. Match policies by Role and Department
        emp_role = (emp.role_title or "").lower()
        emp_dept = (emp.department or department or "").lower()

        matched_policy: Optional[AuthorityPolicy] = None
        for pol in policies:
            role_match = not pol.required_role or (emp_role and pol.required_role.lower() in emp_role)
            dept_match = not pol.department or (emp_dept and pol.department.lower() in emp_dept)

            if role_match and dept_match:
                matched_policy = pol
                break

        if not matched_policy:
            return (
                AuthorityValidationOutcome.UNAUTHORIZED_PERSON,
                f"Employee {emp.canonical_name} ({emp.role_title}) lacks required role or department policy for approval.",
                None,
            )

        # Check target department constraint
        if department and matched_policy.department:
            if department.strip().lower() != matched_policy.department.strip().lower():
                return (
                    AuthorityValidationOutcome.UNAUTHORIZED_PERSON,
                    f"Employee {emp.canonical_name} ({emp.role_title}) has authority in department '{matched_policy.department}', not '{department}'.",
                    None,
                )

        # 4. Check Financial Threshold Limits
        if matched_policy.max_financial_limit is not None and financial_amount is not None:
            if financial_amount > matched_policy.max_financial_limit:
                return (
                    AuthorityValidationOutcome.APPROVAL_LIMITS_EXCEEDED,
                    f"Approved amount {financial_amount} exceeds policy limit {matched_policy.max_financial_limit} for {emp.role_title}.",
                    matched_policy.id,
                )

        return (
            AuthorityValidationOutcome.AUTHORIZED_APPROVER,
            f"Verified under policy '{matched_policy.policy_name}' for role '{emp.role_title}'.",
            matched_policy.id,
        )

    def evaluate_decision_status(
        self,
        stated_status: str,
        evidence_texts: List[str],
        approver_id: Optional[str] = None,
        approved_amount: Optional[float] = None,
        department: Optional[str] = None,
    ) -> Tuple[DecisionLifecycleStatus, AuthorityValidationOutcome, str]:
        """
        Determines the authentic decision status based on evidence statements
        and authority validation.
        """
        all_text = " ".join(evidence_texts).lower()

        # 1. Check for Revocation
        if any(w in all_text for w in self.REVOCATION_KEYWORDS):
            auth_outcome, explanation, _ = self.validate_authority(approver_id, department, approved_amount)
            return (
                DecisionLifecycleStatus.REVOKED,
                auth_outcome,
                f"Evidence establishes revocation/reversal. {explanation}",
            )

        # 2. Check for Rejection
        if any(w in all_text for w in self.REJECTION_KEYWORDS):
            auth_outcome, explanation, _ = self.validate_authority(approver_id, department, approved_amount)
            return (
                DecisionLifecycleStatus.REJECTED,
                auth_outcome,
                f"Evidence establishes explicit rejection. {explanation}",
            )

        # 3. Check for Recommendation or Proposal
        # Core Rule: An email or memo stating "I recommend approval" is PROPOSED, NEVER APPROVED!
        is_recommendation = any(w in all_text for w in self.RECOMMENDATION_KEYWORDS)
        has_approval_word = any(w in all_text for w in self.APPROVAL_KEYWORDS)

        if is_recommendation and not has_approval_word:
            return (
                DecisionLifecycleStatus.PROPOSED,
                AuthorityValidationOutcome.PROPOSAL_ONLY,
                "Evidence contains recommendation or proposal language only. Not an authorized approval.",
            )

        # 4. Check for Approval
        if has_approval_word:
            auth_outcome, explanation, _ = self.validate_authority(approver_id, department, approved_amount)
            if auth_outcome == AuthorityValidationOutcome.AUTHORIZED_APPROVER:
                # Check for conditional language
                if any(w in all_text for w in ["subject to", "conditional", "on condition", "provided that", "pending verification"]):
                    return (
                        DecisionLifecycleStatus.CONDITIONALLY_APPROVED,
                        auth_outcome,
                        f"Conditionally approved with stated conditions. {explanation}",
                    )
                return (
                    DecisionLifecycleStatus.APPROVED,
                    auth_outcome,
                    f"Formally approved by verified authority. {explanation}",
                )
            elif auth_outcome == AuthorityValidationOutcome.APPROVAL_LIMITS_EXCEEDED:
                return (
                    DecisionLifecycleStatus.UNDER_REVIEW,
                    auth_outcome,
                    f"Approval limits exceeded: {explanation}. Flagged for review.",
                )
            else:
                return (
                    DecisionLifecycleStatus.UNDER_REVIEW,
                    auth_outcome,
                    f"Approval claimed but approver authority is unverified ({auth_outcome.value}): {explanation}",
                )

        # 5. Check for Implementation
        if any(w in all_text for w in self.IMPLEMENTATION_KEYWORDS):
            return (
                DecisionLifecycleStatus.IMPLEMENTED,
                AuthorityValidationOutcome.UNKNOWN_AUTHORITY,
                "Evidence indicates implementation activity.",
            )

        # Fallback based on stated_status
        clean_stated = stated_status.upper()
        if "PROPOS" in clean_stated or "RECOMMEND" in clean_stated:
            return (
                DecisionLifecycleStatus.PROPOSED,
                AuthorityValidationOutcome.PROPOSAL_ONLY,
                "Stated as proposal without confirmed approval evidence.",
            )

        return (
            DecisionLifecycleStatus.UNKNOWN,
            AuthorityValidationOutcome.UNKNOWN_AUTHORITY,
            "Insufficient evidence to establish authoritative decision state.",
        )
