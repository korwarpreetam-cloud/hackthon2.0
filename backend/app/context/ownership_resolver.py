import re
import uuid
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session

from backend.app.models.context import DocumentOwnership, Employee, Project
from backend.app.models.document import Document, DocumentChunk
from backend.app.context.schemas import OwnershipRole, ResolutionStatus
from backend.app.context.employee_resolver import employee_resolver
from backend.app.context.confidence import thresholds


class OwnershipResolver:
    """
    Ownership Resolver.
    Distinguishes AUTHOR, UPLOADER, OWNER, LAST_EDITOR, PROJECT_OWNER, RESPONSIBLE_TEAM, REVIEWER, APPROVER.
    Uses verified file metadata and chunk evidence first.
    Never treats roles as interchangeable.
    """

    def __init__(self):
        # Patterns for explicit textual ownership statements
        self.role_patterns = [
            (OwnershipRole.AUTHOR, re.compile(r'(?:authored\s+by|written\s+by|author:\s*)([^\r\n,;:!?]+)', re.IGNORECASE)),
            (OwnershipRole.UPLOADER, re.compile(r'(?:uploaded\s+by|uploader:\s*)([^\r\n,;:!?]+)', re.IGNORECASE)),
            (OwnershipRole.LAST_EDITOR, re.compile(r'(?:last\s+edited\s+by|modified\s+by|editor:\s*)([^\r\n,;:!?]+)', re.IGNORECASE)),
            (OwnershipRole.REVIEWER, re.compile(r'(?:reviewed\s+by|reviewer:\s*)([^\r\n,;:!?]+)', re.IGNORECASE)),
            (OwnershipRole.APPROVER, re.compile(r'(?:approved\s+by|sign[- ]off\s+by|approver:\s*)([^\r\n,;:!?]+)', re.IGNORECASE)),
            (OwnershipRole.OWNER, re.compile(r'(?:owned\s+by|document\s+owner:\s*)([^\r\n,;:!?]+)', re.IGNORECASE)),
        ]

    def resolve_document_ownership(
        self,
        db: Session,
        document: Document,
        chunks: List[DocumentChunk],
    ) -> List[DocumentOwnership]:
        ownership_records: List[DocumentOwnership] = []
        meta = document.metadata_json or {}
        source_meta = meta.get("source_metadata", {})

        # 1. Author from Verified Metadata (DOCX props.author, PDF author, etc.)
        author_name = source_meta.get("author")
        if author_name and str(author_name).strip():
            emp, status, meth, conf, ev = employee_resolver.resolve_single_query(
                db, str(author_name), context_text=document.raw_text
            )
            ownership_records.append(
                DocumentOwnership(
                    id=str(uuid.uuid4()),
                    document_id=document.id,
                    chunk_id=None,
                    ownership_role=OwnershipRole.AUTHOR.value,
                    person_id=emp.id if emp else None,
                    person=emp if emp else None,
                    team_name=None,
                    resolution_status=status.value if emp else ResolutionStatus.CANDIDATE.value,
                    evidence={"source": "source_metadata.author", "raw_value": author_name, **ev},
                    confidence=thresholds.OWNERSHIP_METADATA_VERIFIED if emp else thresholds.OWNERSHIP_INFERRED,
                    recorded_at=datetime.now(timezone.utc),
                )
            )

        # 2. Owner from Metadata (e.g. upload owner field from Layer 1 upload API)
        meta_owner = source_meta.get("owner")
        if meta_owner and str(meta_owner).strip():
            # Check if owner represents a team or person
            if any(term in str(meta_owner).lower() for term in ["team", "dept", "engineering", "security", "marketing", "infra"]):
                ownership_records.append(
                    DocumentOwnership(
                        id=str(uuid.uuid4()),
                        document_id=document.id,
                        chunk_id=None,
                        ownership_role=OwnershipRole.RESPONSIBLE_TEAM.value,
                        person_id=None,
                        team_name=str(meta_owner).strip(),
                        resolution_status=ResolutionStatus.RESOLVED.value,
                        evidence={"source": "source_metadata.owner", "raw_value": meta_owner},
                        confidence=thresholds.OWNERSHIP_METADATA_VERIFIED,
                        recorded_at=datetime.now(timezone.utc),
                    )
                )
            else:
                emp, status, meth, conf, ev = employee_resolver.resolve_single_query(
                    db, str(meta_owner), context_text=document.raw_text
                )
                ownership_records.append(
                    DocumentOwnership(
                        id=str(uuid.uuid4()),
                        document_id=document.id,
                        chunk_id=None,
                        ownership_role=OwnershipRole.OWNER.value,
                        person_id=emp.id if emp else None,
                        person=emp if emp else None,
                        team_name=None,
                        resolution_status=status.value if emp else ResolutionStatus.CANDIDATE.value,
                        evidence={"source": "source_metadata.owner", "raw_value": meta_owner, **ev},
                        confidence=thresholds.OWNERSHIP_METADATA_VERIFIED if emp else thresholds.OWNERSHIP_INFERRED,
                        recorded_at=datetime.now(timezone.utc),
                    )
                )

        # 3. Message Sender -> Author (for SourceType.MESSAGE)
        if document.source_type == "MESSAGE":
            extra_attrs = source_meta.get("extra_attributes", {})
            sender = extra_attrs.get("sender") or source_meta.get("author")
            if sender:
                emp, status, meth, conf, ev = employee_resolver.resolve_single_query(
                    db, str(sender), context_text=document.raw_text
                )
                if not any(r.ownership_role == OwnershipRole.AUTHOR.value for r in ownership_records):
                    ownership_records.append(
                        DocumentOwnership(
                            id=str(uuid.uuid4()),
                            document_id=document.id,
                            chunk_id=chunks[0].id if chunks else None,
                            ownership_role=OwnershipRole.AUTHOR.value,
                            person_id=emp.id if emp else None,
                            person=emp if emp else None,
                            team_name=None,
                            resolution_status=status.value if emp else ResolutionStatus.CANDIDATE.value,
                            evidence={"source": "message_sender", "raw_value": sender, **ev},
                            confidence=thresholds.OWNERSHIP_METADATA_VERIFIED,
                            recorded_at=datetime.now(timezone.utc),
                        )
                    )

        # 4. Textual Ownership mentions in chunks
        # e.g., "authored by Alex", "uploaded by Priya", "last edited by Sam"
        for chk in chunks:
            chunk_text = chk.text or ""
            for role, pattern in self.role_patterns:
                for match in pattern.finditer(chunk_text):
                    target_name = re.sub(r'[,;:!?.]+$', '', match.group(1).strip()).strip()
                    if len(target_name) < 2 or len(target_name) > 60:
                        continue

                    # Avoid duplicate role for exact same person
                    emp, status, meth, conf, ev = employee_resolver.resolve_single_query(
                        db, target_name, context_text=chunk_text
                    )

                    # Only add if not already captured
                    already_present = any(
                        r.ownership_role == role.value and r.person_id == (emp.id if emp else None)
                        for r in ownership_records
                    )
                    if not already_present:
                        ownership_records.append(
                            DocumentOwnership(
                                id=str(uuid.uuid4()),
                                document_id=document.id,
                                chunk_id=chk.id,
                                ownership_role=role.value,
                                person_id=emp.id if emp else None,
                                person=emp if emp else None,
                                team_name=None if emp else target_name,
                                resolution_status=status.value if emp else ResolutionStatus.CANDIDATE.value,
                                evidence={"source": "chunk_text", "expression": match.group(0), "raw_name": target_name, **ev},
                                confidence=thresholds.OWNERSHIP_EXPLICIT_MENTION if emp else thresholds.OWNERSHIP_INFERRED,
                                recorded_at=datetime.now(timezone.utc),
                            )
                        )

        # 5. Fallback: If no ownership resolved at all, mark as UNRESOLVED
        if not ownership_records:
            ownership_records.append(
                DocumentOwnership(
                    id=str(uuid.uuid4()),
                    document_id=document.id,
                    chunk_id=None,
                    ownership_role=OwnershipRole.OWNER.value,
                    person_id=None,
                    team_name=None,
                    resolution_status=ResolutionStatus.UNRESOLVED.value,
                    evidence={"reason": "No author, owner, or uploader metadata found"},
                    confidence=0.0,
                    recorded_at=datetime.now(timezone.utc),
                )
            )

        return ownership_records


ownership_resolver = OwnershipResolver()
