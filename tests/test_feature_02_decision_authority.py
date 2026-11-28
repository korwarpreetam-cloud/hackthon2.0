import pytest
from datetime import datetime, timezone
from backend.app.models.document import Document, DocumentChunk
from backend.app.models.context import Employee, Project
from backend.app.models.validation import AuthorityPolicy, EvidenceVerification, ValidationRun
from backend.app.models.normalization import CanonicalDecision
from backend.app.models.decision_history import DecisionHistory
from backend.app.decisions.enums import (
    DecisionLifecycleStatus,
    AuthorityValidationOutcome,
    EvidenceClassification,
)
from backend.app.decisions.authority_service import DecisionAuthorityService
from backend.app.decisions.lifecycle_service import (
    DecisionLifecycleService,
    InvalidTransitionError,
)
from backend.app.decisions.decision_service import DecisionManagementService
from backend.app.decisions.schemas import (
    DecisionCreateRequest,
    DecisionTransitionRequest,
    DecisionReviewRequest,
)


# =====================================================================
# DEMONSTRATION SCENARIO: The 5-Document Timeline
# =====================================================================

def test_five_document_demonstration_scenario(db_session, client):
    """
    Simulates the core 5-document scenario:
    1. Doc 1: Project proposal recommends ₹50 lakh budget -> PROPOSED (not approved)
    2. Doc 2: VP memo approves ₹40 lakh budget -> APPROVED with ₹40L by authorized approver
    3. Doc 3: Email suggesting ₹55 lakh budget -> PROPOSAL_EVIDENCE / PROPOSED, does not overwrite approval
    4. Doc 4: Committee meeting minutes revokes ₹40 lakh approval -> REVOKED by authority
    5. Doc 5: Outdated status report claims ₹40 lakh is approved -> Stale / Contradicting evidence identified
    """
    # Setup project and authorized VP
    prj = Project(
        id="prj-cloud-mig",
        project_code="PRJ-CLOUD",
        canonical_name="Cloud Migration 2026",
        department="Infrastructure",
        status="ACTIVE",
    )
    vp = Employee(
        id="emp-vp-infra",
        employee_id="EMP-VP-01",
        canonical_name="Vikram Mehta",
        email="vikram.mehta@example.com",
        department="Infrastructure",
        role_title="VP of Infrastructure",
    )
    vp_policy = AuthorityPolicy(
        id="pol-vp-infra",
        policy_name="Infrastructure VP Authority Policy",
        required_role="VP of Infrastructure",
        department="Infrastructure",
        max_financial_limit=10000000.0,  # ₹1 Crore limit
        is_active=True,
    )
    db_session.add_all([prj, vp, vp_policy])
    db_session.commit()

    # -------------------------------------------------------------
    # Document 1: Project Proposal requesting ₹50 lakh
    # -------------------------------------------------------------
    doc1 = Document(
        id="doc-01-proposal",
        source_id="src-doc-01",
        source_type="MANUAL_UPLOAD",
        title="Cloud Migration Project Proposal.pdf",
        original_filename="cloud_prop.pdf",
        file_size=1024,
        mime_type="application/pdf",
        content_hash="hash_doc1",
        raw_text="We recommend and propose a total budget of ₹50,00,000 for phase 1 cloud migration.",
        cleaned_text="We recommend and propose a total budget of ₹50,00,000 for phase 1 cloud migration.",
    )
    db_session.add(doc1)
    db_session.commit()

    val_run1 = ValidationRun(
        id="val-run-01",
        document_id=doc1.id,
        status="COMPLETED",
    )
    db_session.add(val_run1)
    db_session.commit()

    prop_evidence = EvidenceVerification(
        id="ev-01-proposal",
        validation_run_id=val_run1.id,
        evidence_id="ev-01-proposal",
        source_document_id=doc1.id,
        source_chunk_id="chunk-01",
        quoted_text="We recommend and propose a total budget of ₹50,00,000 for phase 1 cloud migration.",
        verification_status="SUPPORTED",
        exact_match=True,
        offset_validation_status="EXACT_OFFSET_MATCH",
        comparison_method="EXACT_CHARACTER_VERIFICATION",
        source_integrity_status="INTACT",
        validation_reason="Verified proposal statement in document",
    )
    db_session.add(prop_evidence)
    db_session.commit()

    # Classification check on doc 1 evidence
    ev1_class = DecisionAuthorityService.classify_evidence_text(prop_evidence.quoted_text)
    assert ev1_class == EvidenceClassification.PROPOSAL_EVIDENCE

    # Create the decision in the system
    create_dto = DecisionCreateRequest(
        title="Cloud Migration Phase 1 Budget",
        description="Budget allocation for phase 1 migration to AWS.",
        category="INFRASTRUCTURE",
        project_id=prj.id,
        department="Infrastructure",
        proposed_amount=5000000.0,
        currency="INR",
        initial_status=DecisionLifecycleStatus.PROPOSED,
        initial_reason="Proposal submitted for review",
        actor_id="lead_architect_01",
        evidence_ids=[prop_evidence.id],
        source_document_id=doc1.id,
    )
    mgmt_service = DecisionManagementService(db_session)
    dec = mgmt_service.create_decision(create_dto)

    assert dec.decision_status == DecisionLifecycleStatus.PROPOSED
    assert dec.proposed_amount == 5000000.0
    assert dec.approved_amount is None
    assert dec.authority_status == AuthorityValidationOutcome.PROPOSAL_ONLY

    # -------------------------------------------------------------
    # Document 2: VP Memo approving ₹40 lakh
    # -------------------------------------------------------------
    doc2 = Document(
        id="doc-02-vp-memo",
        source_id="src-doc-02",
        source_type="MANUAL_UPLOAD",
        title="VP Approval Memo Cloud Migration.docx",
        original_filename="vp_memo.docx",
        file_size=2048,
        mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        content_hash="hash_doc2",
        raw_text="I hereby formally approve the cloud migration project at the capped budget of ₹40,00,000.",
        cleaned_text="I hereby formally approve the cloud migration project at the capped budget of ₹40,00,000.",
    )
    db_session.add(doc2)
    db_session.commit()

    val_run2 = ValidationRun(
        id="val-run-02",
        document_id=doc2.id,
        status="COMPLETED",
    )
    db_session.add(val_run2)
    db_session.commit()

    appr_evidence = EvidenceVerification(
        id="ev-02-approval",
        validation_run_id=val_run2.id,
        evidence_id="ev-02-approval",
        source_document_id=doc2.id,
        source_chunk_id="chunk-02",
        quoted_text="I hereby formally approve the cloud migration project at the capped budget of ₹40,00,000.",
        verification_status="SUPPORTED",
        exact_match=True,
        offset_validation_status="EXACT_OFFSET_MATCH",
        comparison_method="EXACT_CHARACTER_VERIFICATION",
        source_integrity_status="INTACT",
        validation_reason="Verified approval statement by authorized VP",
    )
    db_session.add(appr_evidence)
    db_session.commit()

    ev2_class = DecisionAuthorityService.classify_evidence_text(appr_evidence.quoted_text)
    assert ev2_class == EvidenceClassification.APPROVAL_EVIDENCE

    # VP transitions to APPROVED at ₹40L
    trans_dto = DecisionTransitionRequest(
        target_status=DecisionLifecycleStatus.APPROVED,
        reason="Approved at executive budget review by VP of Infrastructure",
        actor_id=vp.id,
        approver_id=vp.id,
        evidence_id=appr_evidence.id,
        source_document_id=doc2.id,
        approved_amount=4000000.0,
        currency="INR",
        conditions=["Capped at ₹40 lakh", "Quarterly milestone review"],
    )
    approved_dec = mgmt_service.transition_decision_lifecycle(dec.id, trans_dto)

    assert approved_dec.decision_status == DecisionLifecycleStatus.APPROVED
    assert approved_dec.approved_amount == 4000000.0
    assert approved_dec.authority_status == AuthorityValidationOutcome.AUTHORIZED_APPROVER
    assert "Capped at ₹40 lakh" in approved_dec.decision_conditions

    # -------------------------------------------------------------
    # Document 3: Email suggesting ₹55 lakh budget recommendation
    # -------------------------------------------------------------
    email_text = "I strongly suggest and recommend that we allocate ₹55 lakh instead to avoid server downtime."
    ev3_class = DecisionAuthorityService.classify_evidence_text(email_text)
    # Must be classified as recommendation/proposal, NOT approval
    assert ev3_class == EvidenceClassification.PROPOSAL_EVIDENCE

    # Inspect decision: Approved decision must NOT be altered or overwritten by recommendation email
    curr_dec = mgmt_service.get_decision_detail(dec.id)
    assert curr_dec.decision_status == DecisionLifecycleStatus.APPROVED
    assert curr_dec.approved_amount == 4000000.0

    # -------------------------------------------------------------
    # Document 4: Executive Committee Minutes revoking the ₹40L approval
    # -------------------------------------------------------------
    doc4 = Document(
        id="doc-04-revocation",
        source_id="src-doc-04",
        source_type="MANUAL_UPLOAD",
        title="Executive Committee Minutes Nov 2026.pdf",
        original_filename="exec_mins.pdf",
        file_size=3072,
        mime_type="application/pdf",
        content_hash="hash_doc4",
        raw_text="The Executive Committee has formally decided to revoke the ₹40 lakh cloud migration approval due to Q4 reprioritization.",
        cleaned_text="The Executive Committee has formally decided to revoke the ₹40 lakh cloud migration approval due to Q4 reprioritization.",
    )
    db_session.add(doc4)
    db_session.commit()

    val_run4 = ValidationRun(
        id="val-run-04",
        document_id=doc4.id,
        status="COMPLETED",
    )
    db_session.add(val_run4)
    db_session.commit()

    revoke_evidence = EvidenceVerification(
        id="ev-04-revocation",
        validation_run_id=val_run4.id,
        evidence_id="ev-04-revocation",
        source_document_id=doc4.id,
        source_chunk_id="chunk-04",
        quoted_text="The Executive Committee has formally decided to revoke the ₹40 lakh cloud migration approval due to Q4 reprioritization.",
        verification_status="SUPPORTED",
        exact_match=True,
        offset_validation_status="EXACT_OFFSET_MATCH",
        comparison_method="EXACT_CHARACTER_VERIFICATION",
        source_integrity_status="INTACT",
        validation_reason="Verified revocation statement",
    )
    db_session.add(revoke_evidence)
    db_session.commit()

    ev4_class = DecisionAuthorityService.classify_evidence_text(revoke_evidence.quoted_text)
    assert ev4_class == EvidenceClassification.REVOCATION_EVIDENCE

    # Revoke decision
    revoke_dto = DecisionTransitionRequest(
        target_status=DecisionLifecycleStatus.REVOKED,
        reason="Revoked by Executive Committee during Q4 portfolio restructuring",
        actor_id="exec_committee",
        approver_id="exec_committee",
        evidence_id=revoke_evidence.id,
        source_document_id=doc4.id,
    )
    revoked_dec = mgmt_service.transition_decision_lifecycle(dec.id, revoke_dto)

    assert revoked_dec.decision_status == DecisionLifecycleStatus.REVOKED
    assert revoked_dec.revocation_date is not None

    # -------------------------------------------------------------
    # Document 5: Outdated Status Report claiming ₹40L is approved
    # -------------------------------------------------------------
    doc5 = Document(
        id="doc-05-outdated-report",
        source_id="src-doc-05",
        source_type="MANUAL_UPLOAD",
        title="Old Status Report Dec 2026.docx",
        original_filename="status_report.docx",
        file_size=1024,
        mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        content_hash="hash_doc5",
        raw_text="The Cloud Migration is approved at ₹40 lakh and proceeding normally.",
        cleaned_text="The Cloud Migration is approved at ₹40 lakh and proceeding normally.",
    )
    db_session.add(doc5)
    db_session.commit()

    val_run5 = ValidationRun(
        id="val-run-05",
        document_id=doc5.id,
        status="COMPLETED",
    )
    db_session.add(val_run5)
    db_session.commit()

    outdated_evidence = EvidenceVerification(
        id="ev-05-outdated",
        validation_run_id=val_run5.id,
        evidence_id="ev-05-outdated",
        source_document_id=doc5.id,
        source_chunk_id="chunk-05",
        quoted_text="The Cloud Migration is approved at ₹40 lakh and proceeding normally.",
        verification_status="CONTRADICTED",
        exact_match=True,
        offset_validation_status="EXACT_OFFSET_MATCH",
        comparison_method="EXACT_CHARACTER_VERIFICATION",
        source_integrity_status="INTACT",
        validation_reason="Contradicts revocation decision",
    )
    db_session.add(outdated_evidence)
    db_session.commit()

    # Link as contradicting evidence to revoked decision
    mgmt_service.link_evidence_to_decision(
        decision_id=dec.id,
        evidence_id=outdated_evidence.id,
        is_contradicting=True,
    )

    final_dec = mgmt_service.get_decision_detail(dec.id)
    assert final_dec.decision_status == DecisionLifecycleStatus.REVOKED
    assert len(final_dec.contradicting_evidence) >= 1
    assert final_dec.contradicting_evidence[0].evidence_id == outdated_evidence.id
    # Immutable history has tracked the entire lifecycle
    assert len(final_dec.history) >= 2
    assert len(final_dec.contradicting_evidence) >= 1
    assert final_dec.contradicting_evidence[0].evidence_id == outdated_evidence.id
    # Immutable history has tracked the entire lifecycle
    assert len(final_dec.history) >= 2


# =====================================================================
# 20 MANDATORY TEST CASES
# =====================================================================

def test_case_01_proposal_remains_proposed_never_approved(db_session):
    """Case 1: Proposal containing recommendation must remain PROPOSED, never APPROVED."""
    mgmt = DecisionManagementService(db_session)
    dec = mgmt.create_decision(
        DecisionCreateRequest(
            title="Recommendation to adopt GraphQL",
            description="Engineering team suggests adopting GraphQL for mobile services.",
            category="ARCHITECTURE",
            initial_status=DecisionLifecycleStatus.PROPOSED,
            initial_reason="Proposal from technical evaluation",
            actor_id="eng_lead_01",
        )
    )
    assert dec.decision_status == DecisionLifecycleStatus.PROPOSED
    assert dec.authority_status == AuthorityValidationOutcome.PROPOSAL_ONLY


def test_case_02_approval_without_authority_policy(db_session):
    """Case 2: Approval without documented authority policy resolves to UNKNOWN_AUTHORITY."""
    emp = Employee(
        id="emp-no-policy",
        employee_id="EMP-999",
        canonical_name="External Contractor",
        email="contractor@example.com",
        department="Operations",
        role_title="Consultant",
    )
    db_session.add(emp)
    db_session.commit()

    outcome, explanation, _ = DecisionAuthorityService.validate_decision_authority(
        db=db_session,
        approver_id=emp.id,
        decision_category="FINANCE",
        amount=50000.0,
    )
    assert outcome == AuthorityValidationOutcome.UNKNOWN_AUTHORITY


def test_case_03_unauthorized_person_rejection(db_session):
    """Case 3: Approver with policy in different department/category resolves to UNAUTHORIZED_PERSON."""
    emp = Employee(
        id="emp-hr-lead",
        employee_id="EMP-HR-01",
        canonical_name="Sarah Jenkins",
        email="sarah.j@example.com",
        department="Human Resources",
        role_title="HR Director",
    )
    policy = AuthorityPolicy(
        id="pol-hr-lead",
        policy_name="HR Director Hiring Policy",
        required_role="HR Director",
        department="Human Resources",
        max_financial_limit=500000.0,
        is_active=True,
    )
    db_session.add_all([emp, policy])
    db_session.commit()

    outcome, explanation, _ = DecisionAuthorityService.validate_decision_authority(
        db=db_session,
        approver_id=emp.id,
        decision_category="INFRASTRUCTURE",
        department="Engineering",
        amount=100000.0,
    )
    assert outcome == AuthorityValidationOutcome.UNAUTHORIZED_PERSON


def test_case_04_authorized_approver_success(db_session):
    """Case 4: Approver within valid policy and limit resolves to AUTHORIZED_APPROVER."""
    emp = Employee(
        id="emp-eng-dir",
        employee_id="EMP-DIR-01",
        canonical_name="David Clark",
        email="david.clark@example.com",
        department="Engineering",
        role_title="Engineering Director",
    )
    policy = AuthorityPolicy(
        id="pol-eng-dir",
        policy_name="Engineering Director Policy",
        required_role="Engineering Director",
        department="Engineering",
        max_financial_limit=2000000.0,
        is_active=True,
    )
    db_session.add_all([emp, policy])
    db_session.commit()

    outcome, explanation, pol_id = DecisionAuthorityService.validate_decision_authority(
        db=db_session,
        approver_id=emp.id,
        decision_category="ARCHITECTURE",
        department="Engineering",
        amount=1500000.0,
    )
    assert outcome == AuthorityValidationOutcome.AUTHORIZED_APPROVER
    assert pol_id is not None


def test_case_05_conditional_approval(db_session):
    """Case 5: Conditional approval captures conditions and sets CONDITIONALLY_APPROVED."""
    mgmt = DecisionManagementService(db_session)
    dec = mgmt.create_decision(
        DecisionCreateRequest(
            title="Procurement of AI Workstations",
            description="Purchasing 5 GPU workstations.",
            category="EQUIPMENT",
            initial_status=DecisionLifecycleStatus.PROPOSED,
            initial_reason="Proposal for AI lab",
            actor_id="ai_researcher",
        )
    )

    trans = mgmt.transition_decision_lifecycle(
        dec.id,
        DecisionTransitionRequest(
            target_status=DecisionLifecycleStatus.CONDITIONALLY_APPROVED,
            reason="Approved pending power audit and space clearance",
            actor_id="facilities_manager",
            conditions=["Power grid capacity audit completed", "Fire safety sign-off"],
        ),
    )
    assert trans.decision_status == DecisionLifecycleStatus.CONDITIONALLY_APPROVED
    assert len(trans.decision_conditions) == 2


def test_case_06_revocation_by_authorized_body(db_session):
    """Case 6: Revocation by authorized committee transitions status to REVOKED."""
    mgmt = DecisionManagementService(db_session)
    board = Employee(
        id="emp-board-sec",
        employee_id="EMP-BRD-01",
        canonical_name="Board Secretary",
        email="board.sec@example.com",
        department="Governance",
        role_title="Board Member",
    )
    board_policy = AuthorityPolicy(
        id="pol-board",
        policy_name="Board Governance Policy",
        required_role="Board Member",
        department="Governance",
        is_active=True,
    )
    db_session.add_all([board, board_policy])
    db_session.commit()

    dec = mgmt.create_decision(
        DecisionCreateRequest(
            title="Office Expansion Plan",
            description="Board formally approved opening regional office in Austin.",
            category="FACILITIES",
            department="Governance",
            approver_id=board.id,
            decision_status=DecisionLifecycleStatus.APPROVED,
            initial_reason="Board approved expansion",
            actor_id=board.id,
        )
    )
    assert dec.decision_status == DecisionLifecycleStatus.APPROVED

    revoked = mgmt.transition_decision_lifecycle(
        dec.id,
        DecisionTransitionRequest(
            target_status=DecisionLifecycleStatus.REVOKED,
            reason="Revoked due to economic downturn and remote work shift",
            actor_id="board_chairman",
        ),
    )
    assert revoked.decision_status == DecisionLifecycleStatus.REVOKED
    assert revoked.revocation_date is not None


def test_case_07_superseding_decision(db_session):
    """Case 7: Superseding decision sets old decision to SUPERSEDED and links superseded_by_id."""
    mgmt = DecisionManagementService(db_session)
    d1 = mgmt.create_decision(
        DecisionCreateRequest(
            title="Database Standard v1: PostgreSQL 14",
            description="Standardize on PG 14.",
            category="ARCHITECTURE",
            initial_status=DecisionLifecycleStatus.APPROVED,
            initial_reason="Architecture committee decision",
            actor_id="cto_01",
        )
    )

    d2 = mgmt.create_decision(
        DecisionCreateRequest(
            title="Database Standard v2: PostgreSQL 16",
            description="Upgrading organizational baseline to PG 16.",
            category="ARCHITECTURE",
            initial_status=DecisionLifecycleStatus.APPROVED,
            initial_reason="Annual tech stack update",
            actor_id="cto_01",
        )
    )

    mgmt.supersede_decision(
        old_decision_id=d1.id,
        new_decision_id=d2.id,
        reason="PostgreSQL 14 reached end-of-support; standardizing on PG 16",
        actor_id="cto_01",
    )

    updated_d1 = mgmt.get_decision_detail(d1.id)
    assert updated_d1.decision_status == DecisionLifecycleStatus.SUPERSEDED
    assert updated_d1.superseded_by_id == d2.id


def test_case_08_financial_limit_exceeded(db_session):
    """Case 8: Financial limit check: amount exceeding max_financial_limit sets APPROVAL_LIMITS_EXCEEDED."""
    emp = Employee(
        id="emp-manager",
        employee_id="EMP-MGR-01",
        canonical_name="Alice Smith",
        email="alice.smith@example.com",
        department="Engineering",
        role_title="Engineering Manager",
    )
    policy = AuthorityPolicy(
        id="pol-manager",
        policy_name="Engineering Manager Policy",
        required_role="Engineering Manager",
        department="Engineering",
        max_financial_limit=500000.0,  # ₹5 Lakh
        is_active=True,
    )
    db_session.add_all([emp, policy])
    db_session.commit()

    outcome, explanation, _ = DecisionAuthorityService.validate_decision_authority(
        db=db_session,
        approver_id=emp.id,
        decision_category="TOOLS",
        department="Engineering",
        amount=1200000.0,  # ₹12 Lakh exceeds ₹5 Lakh
    )
    assert outcome == AuthorityValidationOutcome.APPROVAL_LIMITS_EXCEEDED


def test_case_09_financial_limit_within_bounds(db_session):
    """Case 9: Financial limit check: amount within limit passes."""
    emp = Employee(
        id="emp-mgr-within",
        employee_id="EMP-MGR-02",
        canonical_name="Bob Smith",
        email="bob.smith@example.com",
        department="Engineering",
        role_title="Engineering Manager",
    )
    policy = AuthorityPolicy(
        id="pol-mgr-within",
        policy_name="Engineering Manager Policy Within",
        required_role="Engineering Manager",
        department="Engineering",
        max_financial_limit=500000.0,
        is_active=True,
    )
    db_session.add_all([emp, policy])
    db_session.commit()

    outcome, explanation, _ = DecisionAuthorityService.validate_decision_authority(
        db=db_session,
        approver_id=emp.id,
        decision_category="TOOLS",
        department="Engineering",
        amount=350000.0,  # ₹3.5 Lakh within ₹5 Lakh limit
    )
    assert outcome == AuthorityValidationOutcome.AUTHORIZED_APPROVER


def test_case_10_invalid_transition_proposed_to_implemented(db_session):
    """Case 10: Invalid state transition (PROPOSED -> IMPLEMENTED directly) raises InvalidTransitionError."""
    mgmt = DecisionManagementService(db_session)
    dec = mgmt.create_decision(
        DecisionCreateRequest(
            title="Switch from Slack to Teams",
            description="Proposal to switch chat client.",
            category="IT_OPS",
            initial_status=DecisionLifecycleStatus.PROPOSED,
            initial_reason="Vendor pitch",
            actor_id="it_admin",
        )
    )

    with pytest.raises(InvalidTransitionError):
        mgmt.transition_decision_lifecycle(
            dec.id,
            DecisionTransitionRequest(
                target_status=DecisionLifecycleStatus.IMPLEMENTED,
                reason="Skipping approval and deploying immediately",
                actor_id="it_admin",
            ),
        )


def test_case_11_invalid_transition_revoked_to_approved(db_session):
    """Case 11: Invalid state transition (REVOKED -> APPROVED directly) raises InvalidTransitionError."""
    mgmt = DecisionManagementService(db_session)
    dec = mgmt.create_decision(
        DecisionCreateRequest(
            title="Cancelled vendor agreement",
            description="Old vendor agreement.",
            category="LEGAL",
            initial_status=DecisionLifecycleStatus.REVOKED,
            initial_reason="Terminated contract",
            actor_id="legal_lead",
        )
    )

    with pytest.raises(InvalidTransitionError):
        mgmt.transition_decision_lifecycle(
            dec.id,
            DecisionTransitionRequest(
                target_status=DecisionLifecycleStatus.APPROVED,
                reason="Attempting to re-approve without under review phase",
                actor_id="legal_lead",
            ),
        )


def test_case_12_cycle_detection_in_superseding(db_session):
    """Case 12: Cycle detection in supersedes relationship prevents loops (A -> B -> A)."""
    mgmt = DecisionManagementService(db_session)
    a = mgmt.create_decision(
        DecisionCreateRequest(
            title="Standard A",
            description="Policy A",
            category="POLICY",
            initial_status=DecisionLifecycleStatus.APPROVED,
            initial_reason="First standard",
            actor_id="cto_01",
        )
    )
    b = mgmt.create_decision(
        DecisionCreateRequest(
            title="Standard B",
            description="Policy B",
            category="POLICY",
            initial_status=DecisionLifecycleStatus.APPROVED,
            initial_reason="Second standard",
            actor_id="cto_01",
        )
    )

    # A is superseded by B
    mgmt.supersede_decision(
        old_decision_id=a.id,
        new_decision_id=b.id,
        reason="B replaces A",
        actor_id="cto_01",
    )

    # Attempting to make B superseded by A must fail due to cycle detection
    with pytest.raises(ValueError, match="Circular superseding dependency"):
        mgmt.supersede_decision(
            old_decision_id=b.id,
            new_decision_id=a.id,
            reason="Cycle creation attempt",
            actor_id="cto_01",
        )


def test_case_13_evidence_classification_proposal_vs_approval():
    """Case 13: Evidence classification distinguishes APPROVAL_EVIDENCE vs PROPOSAL_EVIDENCE."""
    prop_text = "I recommend that we propose a phased roll-out for the mobile client."
    appr_text = "We hereby formally authorize and approve the budget and plan for phase 1."

    assert DecisionAuthorityService.classify_evidence_text(prop_text) == EvidenceClassification.PROPOSAL_EVIDENCE
    assert DecisionAuthorityService.classify_evidence_text(appr_text) == EvidenceClassification.APPROVAL_EVIDENCE


def test_case_14_evidence_classification_revocation():
    """Case 14: Evidence classification distinguishes REVOCATION_EVIDENCE."""
    revoke_text = "The governance board has decided to rescind and revoke the previously approved contract."
    assert DecisionAuthorityService.classify_evidence_text(revoke_text) == EvidenceClassification.REVOCATION_EVIDENCE


def test_case_15_outdated_document_contradiction_flag(db_session):
    """Case 15: Outdated document claiming revoked decision is approved is flagged as contradiction."""
    mgmt = DecisionManagementService(db_session)
    dec = mgmt.create_decision(
        DecisionCreateRequest(
            title="Project Phoenix Phase 3",
            description="Phase 3 expansion",
            category="STRATEGY",
            initial_status=DecisionLifecycleStatus.REVOKED,
            initial_reason="Project discontinued",
            actor_id="ceo_01",
        )
    )

    doc = Document(
        id="doc-stale-01",
        source_id="src-stale-01",
        source_type="MANUAL_UPLOAD",
        title="Stale Newsletter.pdf",
        original_filename="stale.pdf",
        file_size=512,
        mime_type="application/pdf",
        content_hash="hash_stale",
        raw_text="Project Phoenix is confirmed approved and executing.",
        cleaned_text="Project Phoenix is confirmed approved and executing.",
    )
    db_session.add(doc)
    db_session.commit()

    val_run_stale = ValidationRun(
        id="val-run-stale-01",
        document_id=doc.id,
        status="COMPLETED",
    )
    db_session.add(val_run_stale)
    db_session.commit()

    ev = EvidenceVerification(
        id="ev-stale-01",
        validation_run_id=val_run_stale.id,
        evidence_id="ev-stale-01",
        source_document_id=doc.id,
        source_chunk_id="chk-01",
        quoted_text="Project Phoenix is confirmed approved and executing.",
        verification_status="CONTRADICTED",
        exact_match=True,
        offset_validation_status="EXACT_OFFSET_MATCH",
        comparison_method="EXACT_CHARACTER_VERIFICATION",
        source_integrity_status="INTACT",
        validation_reason="Contradicts cancellation",
    )
    db_session.add(ev)
    db_session.commit()

    mgmt.link_evidence_to_decision(dec.id, ev.id, is_contradicting=True)
    d = mgmt.get_decision_detail(dec.id)
    assert len(d.contradicting_evidence) >= 1
    assert d.contradicting_evidence[0].exact_quote == ev.quoted_text


def test_case_16_human_review_confirm_action(db_session):
    """Case 16: Human review action CONFIRM resolves review and updates authority status."""
    mgmt = DecisionManagementService(db_session)
    dec = mgmt.create_decision(
        DecisionCreateRequest(
            title="Special Equipment Purchase",
            description="Hardware for lab",
            category="HARDWARE",
            initial_status=DecisionLifecycleStatus.UNDER_REVIEW,
            initial_reason="Awaiting compliance sign-off",
            actor_id="lab_tech",
        )
    )

    reviewed = mgmt.resolve_human_review(
        dec.id,
        DecisionReviewRequest(
            action="CONFIRM",
            reason="Verified offline approval minutes from VP of Hardware",
            reviewer_id="compliance_auditor_01",
            override_authority=True,
        ),
    )
    assert reviewed.authority_status == AuthorityValidationOutcome.AUTHORIZED_APPROVER
    assert reviewed.decision_status == DecisionLifecycleStatus.APPROVED


def test_case_17_human_review_reject_action(db_session):
    """Case 17: Human review action REJECT transitions decision to REJECTED."""
    mgmt = DecisionManagementService(db_session)
    dec = mgmt.create_decision(
        DecisionCreateRequest(
            title="Unauthorized SaaS Subscription",
            description="Subscription purchased without IT review",
            category="IT_OPS",
            initial_status=DecisionLifecycleStatus.UNDER_REVIEW,
            initial_reason="Flagged by procurement",
            actor_id="ops_specialist",
        )
    )

    rejected = mgmt.resolve_human_review(
        dec.id,
        DecisionReviewRequest(
            action="REJECT",
            reason="Unapproved software violates security policy",
            reviewer_id="security_officer_01",
        ),
    )
    assert rejected.decision_status == DecisionLifecycleStatus.REJECTED


def test_case_18_immutable_audit_trail_history(db_session):
    """Case 18: Decision history audit trail records all transitions with actor, reason, and timestamp."""
    chief = Employee(
        id="emp-chief-arch",
        employee_id="EMP-ARCH-01",
        canonical_name="Chief Architect",
        email="chief.arch@example.com",
        department="Engineering",
        role_title="Chief Architect",
    )
    policy = AuthorityPolicy(
        id="pol-chief-arch",
        policy_name="Chief Architect Policy",
        required_role="Chief Architect",
        department="Engineering",
        is_active=True,
    )
    db_session.add_all([chief, policy])
    db_session.commit()

    mgmt = DecisionManagementService(db_session)
    dec = mgmt.create_decision(
        DecisionCreateRequest(
            title="Multi-cloud Policy",
            description="Policy on cloud redundancy",
            category="STRATEGY",
            department="Engineering",
            initial_status=DecisionLifecycleStatus.PROPOSED,
            initial_reason="Initial proposal",
            actor_id="eng_lead",
        )
    )

    # 1. Transition to UNDER_REVIEW
    mgmt.transition_decision_lifecycle(
        dec.id,
        DecisionTransitionRequest(
            target_status=DecisionLifecycleStatus.UNDER_REVIEW,
            reason="Submitted to architecture committee",
            actor_id="eng_lead",
        ),
    )

    # 2. Transition to APPROVED
    mgmt.transition_decision_lifecycle(
        dec.id,
        DecisionTransitionRequest(
            target_status=DecisionLifecycleStatus.APPROVED,
            reason="Approved by architecture committee",
            actor_id=chief.id,
            approver_id=chief.id,
        ),
    )

    history = mgmt.get_decision_history(dec.id)
    assert len(history) == 3
    # Check chronological transitions
    assert history[0].previous_status is None
    assert history[0].new_status == "PROPOSED"
    assert history[1].previous_status == "PROPOSED"
    assert history[1].new_status == "UNDER_REVIEW"
    assert history[2].previous_status == "UNDER_REVIEW"
    assert history[2].new_status == "APPROVED"


def test_case_19_api_filtering_and_search(client, db_session):
    """Case 19: REST API GET /api/v1/decisions supports filtering by status, authority, and search."""
    cfo = Employee(
        id="emp-cfo-01",
        employee_id="EMP-CFO-01",
        canonical_name="Chief Financial Officer",
        email="cfo@example.com",
        department="Finance",
        role_title="CFO",
    )
    cfo_pol = AuthorityPolicy(
        id="pol-cfo-01",
        policy_name="CFO Policy",
        required_role="CFO",
        department="Finance",
        is_active=True,
    )
    db_session.add_all([cfo, cfo_pol])
    db_session.commit()

    mgmt = DecisionManagementService(db_session)
    d1 = mgmt.create_decision(
        DecisionCreateRequest(
            title="Project Apollo Budget 2026",
            description="CFO formally approved annual budget for Apollo.",
            category="BUDGET",
            department="Finance",
            approver_id=cfo.id,
            decision_status=DecisionLifecycleStatus.APPROVED,
            initial_reason="Annual signoff",
            actor_id=cfo.id,
        )
    )
    d2 = mgmt.create_decision(
        DecisionCreateRequest(
            title="Project Apollo Scope Expansion",
            description="Add mobile app to Apollo",
            category="SCOPE",
            department="Engineering",
            initial_status=DecisionLifecycleStatus.PROPOSED,
            initial_reason="Feature request",
            actor_id="pm_01",
        )
    )

    # Filter by status APPROVED
    res_appr = client.get("/api/v1/decisions?status=APPROVED", headers={"X-User-Role": "ADMIN"})
    assert res_appr.status_code == 200
    items_appr = res_appr.json()
    assert any(item["id"] == d1.id for item in items_appr)
    assert not any(item["id"] == d2.id for item in items_appr)

    # Filter by search
    res_search = client.get("/api/v1/decisions?search=Expansion", headers={"X-User-Role": "ADMIN"})
    assert res_search.status_code == 200
    items_search = res_search.json()
    assert any(item["id"] == d2.id for item in items_search)


def test_case_20_api_dashboard_metrics(client, db_session):
    """Case 20: REST API GET /api/v1/decisions/metrics calculates correct counts across all statuses."""
    res = client.get("/api/v1/decisions/metrics", headers={"X-User-Role": "ADMIN"})
    assert res.status_code == 200
    metrics = res.json()
    assert "total_decisions" in metrics
    assert "approved_decisions" in metrics
    assert "proposed_decisions" in metrics
    assert "revoked_decisions" in metrics
    assert metrics["total_decisions"] >= metrics["approved_decisions"] + metrics["proposed_decisions"]
