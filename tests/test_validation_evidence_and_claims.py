import pytest
from backend.app.models.document import Document, DocumentChunk
from backend.app.normalization.schemas import ProvenanceLink, NormalizedClaimRecord
from backend.app.validation.evidence.evidence_verification_service import EvidenceVerificationService
from backend.app.validation.claims.claim_validation_service import ClaimValidationService
from backend.app.validation.enums import EvidenceVerificationOutcome, ClaimValidationOutcome


def test_evidence_verification_exact_and_normalized(db_session):
    """Test exact quote matching and whitespace-normalized quote matching."""
    doc = Document(
        id="doc-ev-test-1",
        source_type="TXT",
        source_id="src1",
        title="Test Doc",
        original_filename="test.txt",
        file_size=500,
        content_hash="hash123",
        raw_text="The board approved the budget allocation of $500,000 for FY2025.",
        cleaned_text="The board approved the budget allocation of $500,000 for FY2025.",
        processing_status="COMPLETED",
    )
    db_session.add(doc)
    db_session.commit()

    service = EvidenceVerificationService(db_session)

    # 1. Exact match
    link_exact = ProvenanceLink(
        document_id=doc.id,
        source_record_id="claim-1",
        source_record_type="CLAIM",
        quoted_text="approved the budget allocation",
        start_position=10,
        end_position=40,
    )
    res_exact = service.verify_provenance_link(link_exact, "run-1")
    assert res_exact.verification_status == EvidenceVerificationOutcome.VERIFIED_EXACT
    assert res_exact.exact_match is True

    # 2. Normalized whitespace match
    link_norm = ProvenanceLink(
        document_id=doc.id,
        source_record_id="claim-2",
        source_record_type="CLAIM",
        quoted_text="approved   the   budget   allocation",
    )
    res_norm = service.verify_provenance_link(link_norm, "run-1")
    assert res_norm.verification_status == EvidenceVerificationOutcome.VERIFIED_NORMALIZED_SOURCE

    # 3. Quote not found
    link_missing = ProvenanceLink(
        document_id=doc.id,
        source_record_id="claim-3",
        source_record_type="CLAIM",
        quoted_text="completely unmentioned sentence in document",
    )
    res_missing = service.verify_provenance_link(link_missing, "run-1")
    assert res_missing.verification_status == EvidenceVerificationOutcome.QUOTE_NOT_FOUND


def test_claim_validation_proposal_vs_approval_safeguard(db_session):
    """Rule: A recommendation or proposal must NOT be validated as an approved fact."""
    doc = Document(
        id="doc-proposal-1",
        source_type="TXT",
        source_id="src2",
        title="Proposal Memo",
        original_filename="memo.txt",
        file_size=500,
        content_hash="hash_memo",
        raw_text="We should migrate our database to PostgreSQL next quarter.",
        cleaned_text="We should migrate our database to PostgreSQL next quarter.",
        processing_status="COMPLETED",
    )
    db_session.add(doc)
    db_session.commit()

    ev_service = EvidenceVerificationService(db_session)
    claim_service = ClaimValidationService(db_session)

    link = ProvenanceLink(
        document_id=doc.id,
        source_record_id="claim-prop",
        source_record_type="CLAIM",
        quoted_text="We should migrate our database to PostgreSQL",
    )
    ver_rec = ev_service.verify_provenance_link(link, "run-1")

    # Claim incorrectly asserts that migration was approved
    claim_approved = NormalizedClaimRecord(
        normalized_claim_id="norm-claim-appr",
        canonical_claim_text="PostgreSQL migration was approved",
        normalized_predicate="approved",
        normalized_object="PostgreSQL migration",
        claim_fingerprint="fp1",
    )

    val_res = claim_service.validate_claim(claim_approved, [ver_rec])
    # Must be INSUFFICIENT_EVIDENCE, not SUPPORTED!
    assert val_res.validation_outcome == ClaimValidationOutcome.INSUFFICIENT_EVIDENCE
    assert "proposal or recommendation" in val_res.explanation
