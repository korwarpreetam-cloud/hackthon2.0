import re
import uuid
from typing import List, Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import func

from backend.app.models.context import Project, ProjectAlias, ProjectMention, ProjectMembership
from backend.app.models.document import DocumentChunk
from backend.app.context.schemas import ResolutionStatus, ResolutionMethod, ProjectMentionOutput
from backend.app.context.confidence import thresholds


class ProjectResolver:
    """
    Project Resolver.
    Maps project codes, canonical names, and aliases to canonical Project entities.
    Preserves ambiguity, never fabricates projects or memberships.
    """

    def __init__(self):
        self.project_code_regex = re.compile(r'\b(?:PRJ[-_]?[A-Z0-9]{2,12}|PROJ[-_]?[A-Z0-9]{2,12})\b', re.IGNORECASE)

    def resolve_single_query(
        self,
        db: Session,
        query_text: str,
        context_text: Optional[str] = None,
        department_hint: Optional[str] = None,
    ) -> Tuple[Optional[Project], ResolutionStatus, ResolutionMethod, float, Dict[str, Any]]:
        clean_query = query_text.strip()
        if not clean_query:
            return None, ResolutionStatus.UNRESOLVED, ResolutionMethod.UNRESOLVED, 0.0, {}

        # 1. Exact Project Code Matching
        prj_by_code = db.query(Project).filter(
            func.upper(Project.project_code) == clean_query.upper()
        ).first()

        if prj_by_code:
            return (
                prj_by_code,
                ResolutionStatus.RESOLVED,
                ResolutionMethod.EXACT_ID,
                thresholds.PROJECT_EXACT_CODE,
                {"matched_on": "project_code", "value": prj_by_code.project_code},
            )

        # 2. Exact Canonical Name Matching
        canonical_projects = db.query(Project).filter(
            func.lower(Project.canonical_name) == clean_query.lower()
        ).all()

        if len(canonical_projects) == 1:
            return (
                canonical_projects[0],
                ResolutionStatus.RESOLVED,
                ResolutionMethod.CANONICAL_NAME,
                thresholds.PROJECT_CANONICAL_NAME,
                {"matched_on": "canonical_name", "value": canonical_projects[0].canonical_name},
            )
        elif len(canonical_projects) > 1:
            resolved, conf, ev = self._disambiguate_projects(canonical_projects, context_text, department_hint)
            if resolved:
                return resolved, ResolutionStatus.RESOLVED, ResolutionMethod.CONTEXT_ASSISTED, conf, ev
            return (
                None,
                ResolutionStatus.AMBIGUOUS,
                ResolutionMethod.CONTEXT_ASSISTED,
                thresholds.AMBIGUOUS_THRESHOLD,
                {"candidates": [p.project_code for p in canonical_projects], "reason": "Multiple projects with same canonical name"},
            )

        # 3. Verified Alias Matching
        aliases = db.query(ProjectAlias).filter(
            func.lower(ProjectAlias.alias) == clean_query.lower()
        ).all()

        if len(aliases) == 1:
            prj = db.query(Project).filter(Project.id == aliases[0].project_id).first()
            if prj:
                return (
                    prj,
                    ResolutionStatus.RESOLVED,
                    ResolutionMethod.ALIAS,
                    thresholds.PROJECT_ALIAS,
                    {"matched_on": "alias", "alias": aliases[0].alias, "alias_type": aliases[0].alias_type},
                )
        elif len(aliases) > 1:
            candidates = [db.query(Project).filter(Project.id == a.project_id).first() for a in aliases]
            candidates = [c for c in candidates if c]
            resolved, conf, ev = self._disambiguate_projects(candidates, context_text, department_hint)
            if resolved:
                return resolved, ResolutionStatus.RESOLVED, ResolutionMethod.CONTEXT_ASSISTED, conf, ev
            return (
                None,
                ResolutionStatus.AMBIGUOUS,
                ResolutionMethod.ALIAS,
                thresholds.AMBIGUOUS_THRESHOLD,
                {"candidates": [c.project_code for c in candidates], "reason": "Multiple project alias matches"},
            )

        # 4. Unresolved
        return (
            None,
            ResolutionStatus.UNRESOLVED,
            ResolutionMethod.UNRESOLVED,
            0.0,
            {"reason": f"No project found matching '{clean_query}'"},
        )

    def _disambiguate_projects(
        self,
        candidates: List[Project],
        context_text: Optional[str],
        department_hint: Optional[str],
    ) -> Tuple[Optional[Project], float, Dict[str, Any]]:
        if not context_text and not department_hint:
            return None, thresholds.AMBIGUOUS_THRESHOLD, {"reason": "No context for project disambiguation"}

        combined = f"{context_text or ''} {department_hint or ''}".lower()
        scores: List[Tuple[Project, int, str]] = []

        for cand in candidates:
            score = 0
            reasons = []
            if cand.department and cand.department.lower() in combined:
                score += 3
                reasons.append(f"Department '{cand.department}' matched in context")
            if cand.description and any(w.lower() in combined for w in cand.description.split() if len(w) > 4):
                score += 2
                reasons.append("Project description keywords matched in context")
            scores.append((cand, score, "; ".join(reasons)))

        scores.sort(key=lambda x: x[1], reverse=True)
        top_cand, top_score, top_evidence = scores[0]

        if top_score > 0 and (len(scores) == 1 or top_score > scores[1][1]):
            return top_cand, thresholds.PROJECT_CONTEXT_ASSISTED, {"evidence": top_evidence, "candidate": top_cand.project_code}

        return None, thresholds.AMBIGUOUS_THRESHOLD, {"candidates": [s[0].project_code for s in scores]}

    def resolve_document_projects(
        self,
        db: Session,
        document_id: str,
        full_text: str,
        chunks: List[DocumentChunk],
        document_metadata: Optional[Dict[str, Any]] = None,
    ) -> List[ProjectMention]:
        mentions: List[ProjectMention] = []
        known_projects = db.query(Project).filter(Project.is_active.is_(True)).all()
        known_aliases = db.query(ProjectAlias).all()

        # 1. Metadata check first
        meta = document_metadata or {}
        source_meta = meta.get("source_metadata", {})
        meta_project_id = source_meta.get("project_id") or meta.get("project_id")
        if meta_project_id:
            prj, st, meth, conf, ev = self.resolve_single_query(db, meta_project_id, context_text=full_text)
            if prj:
                mentions.append(
                    ProjectMention(
                        id=str(uuid.uuid4()),
                        document_id=document_id,
                        chunk_id=chunks[0].id if chunks else None,
                        original_text=meta_project_id,
                        project_id=prj.id,
                        project=prj,
                        resolution_status=st.value,
                        resolution_method=ResolutionMethod.METADATA_MATCH.value,
                        confidence=thresholds.PROJECT_METADATA,
                        evidence={"source": "document_metadata", **ev},
                    )
                )

        # 2. Project Codes in text (PRJ-XYZ, etc.)
        for code_match in self.project_code_regex.finditer(full_text):
            raw_code = code_match.group(0)
            if any(m.original_text.lower() == raw_code.lower() for m in mentions):
                continue
            prj, st, meth, conf, ev = self.resolve_single_query(db, raw_code, context_text=full_text)
            chunk_id = self._find_enclosing_chunk(code_match.start(), chunks)
            mentions.append(
                ProjectMention(
                    id=str(uuid.uuid4()),
                    document_id=document_id,
                    chunk_id=chunk_id,
                    original_text=raw_code,
                    project_id=prj.id if prj else None,
                    project=prj if prj else None,
                    resolution_status=st.value,
                    resolution_method=meth.value,
                    confidence=conf,
                    evidence=ev,
                )
            )

        # 3. Known canonical names and aliases in text
        candidates_to_search = set()
        for p in known_projects:
            candidates_to_search.add(p.canonical_name)
        for a in known_aliases:
            candidates_to_search.add(a.alias)

        for cand in candidates_to_search:
            pattern = re.compile(rf'\b{re.escape(cand)}\b', re.IGNORECASE)
            for m in pattern.finditer(full_text):
                matched_str = m.group(0)
                if any(ex.original_text.lower() == matched_str.lower() for ex in mentions):
                    continue

                chunk_id = self._find_enclosing_chunk(m.start(), chunks)
                chunk_context = next((c.text for c in chunks if c.id == chunk_id), full_text)
                prj, st, meth, conf, ev = self.resolve_single_query(db, matched_str, context_text=chunk_context)

                mentions.append(
                    ProjectMention(
                        id=str(uuid.uuid4()),
                        document_id=document_id,
                        chunk_id=chunk_id,
                        original_text=matched_str,
                        project_id=prj.id if prj else None,
                        project=prj if prj else None,
                        resolution_status=st.value,
                        resolution_method=meth.value,
                        confidence=conf,
                        evidence=ev,
                    )
                )

        return mentions

    def _find_enclosing_chunk(self, char_pos: int, chunks: List[DocumentChunk]) -> Optional[str]:
        for chk in chunks:
            if chk.start_position is not None and chk.end_position is not None:
                if chk.start_position <= char_pos <= chk.end_position:
                    return chk.id
        return chunks[0].id if chunks else None


project_resolver = ProjectResolver()
