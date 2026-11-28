import re
import uuid
from typing import List, Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import func

from backend.app.models.context import Employee, EmployeeAlias, EmployeeMention
from backend.app.models.document import DocumentChunk
from backend.app.context.schemas import ResolutionStatus, ResolutionMethod, EmployeeMentionOutput
from backend.app.context.confidence import thresholds


class EmployeeResolver:
    """
    Robust Employee Resolver.
    Identifies employee references in document text and maps them to canonical records.
    Never invents employees. Preserves ambiguity when evidence is inconclusive.
    """

    def __init__(self):
        self.email_regex = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b')
        self.employee_id_regex = re.compile(r'\b(?:EMP[-_]?)(\d{3,8})\b', re.IGNORECASE)

    def resolve_single_query(
        self,
        db: Session,
        query_text: str,
        context_text: Optional[str] = None,
        department_hint: Optional[str] = None,
    ) -> Tuple[Optional[Employee], ResolutionStatus, ResolutionMethod, float, Dict[str, Any]]:
        """
        Resolves a single textual reference to an Employee.
        """
        clean_query = query_text.strip()
        if not clean_query:
            return None, ResolutionStatus.UNRESOLVED, ResolutionMethod.UNRESOLVED, 0.0, {}

        # 1. Exact Employee ID matching
        id_match = self.employee_id_regex.search(clean_query)
        emp_by_id = None
        if id_match:
            raw_id = id_match.group(0).upper().replace("_", "-")
            emp_by_id = db.query(Employee).filter(
                (func.upper(Employee.employee_id) == raw_id.upper()) |
                (func.upper(Employee.employee_id) == f"EMP{id_match.group(1)}")
            ).first()
        else:
            emp_by_id = db.query(Employee).filter(
                func.upper(Employee.employee_id) == clean_query.upper()
            ).first()

        if emp_by_id:
            return (
                emp_by_id,
                ResolutionStatus.RESOLVED,
                ResolutionMethod.EXACT_ID,
                thresholds.EXACT_ID,
                {"matched_on": "employee_id", "value": emp_by_id.employee_id},
            )

        # 2. Exact Email matching
        email_match = self.email_regex.search(clean_query)
        target_email = email_match.group(0).lower() if email_match else clean_query.lower()
        if "@" in target_email:
            emp_by_email = db.query(Employee).filter(
                func.lower(Employee.email) == target_email
            ).first()
            if emp_by_email:
                return (
                    emp_by_email,
                    ResolutionStatus.RESOLVED,
                    ResolutionMethod.EXACT_EMAIL,
                    thresholds.EXACT_EMAIL,
                    {"matched_on": "email", "value": emp_by_email.email},
                )

        # 3. Canonical Name Matching (Exact case-insensitive)
        exact_name_emps = db.query(Employee).filter(
            func.lower(Employee.canonical_name) == clean_query.lower()
        ).all()

        if len(exact_name_emps) == 1:
            return (
                exact_name_emps[0],
                ResolutionStatus.RESOLVED,
                ResolutionMethod.CANONICAL_NAME,
                thresholds.CANONICAL_NAME,
                {"matched_on": "canonical_name", "value": exact_name_emps[0].canonical_name},
            )
        elif len(exact_name_emps) > 1:
            # Multiple employees with exact same name -> Context Assisted Disambiguation
            resolved, conf, ev = self._disambiguate_candidates(exact_name_emps, context_text, department_hint)
            if resolved:
                return resolved, ResolutionStatus.RESOLVED, ResolutionMethod.CONTEXT_ASSISTED, conf, ev
            return (
                None,
                ResolutionStatus.AMBIGUOUS,
                ResolutionMethod.CONTEXT_ASSISTED,
                thresholds.AMBIGUOUS_THRESHOLD,
                {"candidates": [e.employee_id for e in exact_name_emps], "reason": "Multiple exact canonical name matches"},
            )

        # 4. Alias Matching
        aliases = db.query(EmployeeAlias).filter(
            func.lower(EmployeeAlias.alias) == clean_query.lower()
        ).all()

        if len(aliases) == 1:
            emp = db.query(Employee).filter(Employee.id == aliases[0].employee_id).first()
            if emp:
                return (
                    emp,
                    ResolutionStatus.RESOLVED,
                    ResolutionMethod.ALIAS,
                    thresholds.ALIAS_EXACT,
                    {"matched_on": "alias", "alias": aliases[0].alias, "alias_type": aliases[0].alias_type},
                )
        elif len(aliases) > 1:
            candidates = [db.query(Employee).filter(Employee.id == a.employee_id).first() for a in aliases]
            candidates = [c for c in candidates if c]
            resolved, conf, ev = self._disambiguate_candidates(candidates, context_text, department_hint)
            if resolved:
                return resolved, ResolutionStatus.RESOLVED, ResolutionMethod.CONTEXT_ASSISTED, conf, ev
            return (
                None,
                ResolutionStatus.AMBIGUOUS,
                ResolutionMethod.ALIAS,
                thresholds.AMBIGUOUS_THRESHOLD,
                {"candidates": [c.employee_id for c in candidates], "reason": "Multiple alias matches without distinguishing context"},
            )

        # 5. First-name / Prefix Partial Matching (Normalized name matching)
        # e.g., "Alex" matching "Alex Morgan" or "Alex Johnson"
        all_emps = db.query(Employee).filter(Employee.is_active.is_(True)).all()
        prefix_matches = []
        for emp in all_emps:
            tokens = emp.canonical_name.lower().split()
            if clean_query.lower() in tokens or emp.canonical_name.lower().startswith(clean_query.lower()):
                prefix_matches.append(emp)

        if len(prefix_matches) == 1:
            return (
                prefix_matches[0],
                ResolutionStatus.RESOLVED,
                ResolutionMethod.NORMALIZED_NAME,
                thresholds.NORMALIZED_NAME,
                {"matched_on": "normalized_name_token", "value": prefix_matches[0].canonical_name},
            )
        elif len(prefix_matches) > 1:
            resolved, conf, ev = self._disambiguate_candidates(prefix_matches, context_text, department_hint)
            if resolved:
                return resolved, ResolutionStatus.RESOLVED, ResolutionMethod.CONTEXT_ASSISTED, conf, ev
            return (
                None,
                ResolutionStatus.AMBIGUOUS,
                ResolutionMethod.CONTEXT_ASSISTED,
                thresholds.AMBIGUOUS_THRESHOLD,
                {"candidates": [c.employee_id for c in prefix_matches], "reason": "Ambiguous first-name or token reference"},
            )

        # 6. Unresolved
        return (
            None,
            ResolutionStatus.UNRESOLVED,
            ResolutionMethod.UNRESOLVED,
            0.0,
            {"reason": f"No employee found matching '{clean_query}'"},
        )

    def _disambiguate_candidates(
        self,
        candidates: List[Employee],
        context_text: Optional[str],
        department_hint: Optional[str],
    ) -> Tuple[Optional[Employee], float, Dict[str, Any]]:
        """
        Disambiguates between multiple candidate employees using department or textual clues.
        """
        if not context_text and not department_hint:
            return None, thresholds.AMBIGUOUS_THRESHOLD, {"reason": "No context provided for disambiguation"}

        combined_context = f"{context_text or ''} {department_hint or ''}".lower()

        scores: List[Tuple[Employee, int, str]] = []
        for cand in candidates:
            score = 0
            reasons = []
            if cand.department and cand.department.lower() in combined_context:
                score += 3
                reasons.append(f"Department '{cand.department}' matched in context")
            if cand.role_title and cand.role_title.lower() in combined_context:
                score += 2
                reasons.append(f"Role '{cand.role_title}' matched in context")
            
            # Check last name in context if query was just first name
            last_name = cand.canonical_name.split()[-1].lower() if len(cand.canonical_name.split()) > 1 else ""
            if last_name and last_name in combined_context:
                score += 4
                reasons.append(f"Last name '{last_name}' matched in context")

            scores.append((cand, score, "; ".join(reasons)))

        # Sort descending by score
        scores.sort(key=lambda x: x[1], reverse=True)
        top_cand, top_score, top_evidence = scores[0]

        # Ensure top score strictly beats runner-up
        if top_score > 0 and (len(scores) == 1 or top_score > scores[1][1]):
            return top_cand, thresholds.CONTEXT_ASSISTED_HIGH, {"evidence": top_evidence, "candidate": top_cand.employee_id}

        return None, thresholds.AMBIGUOUS_THRESHOLD, {"scores": [(s[0].employee_id, s[1]) for s in scores]}

    def resolve_document_mentions(
        self,
        db: Session,
        document_id: str,
        full_text: str,
        chunks: List[DocumentChunk],
        document_metadata: Optional[Dict[str, Any]] = None,
    ) -> List[EmployeeMention]:
        """
        Scan full text and chunks for employee mentions and resolve them.
        """
        mentions: List[EmployeeMention] = []
        known_employees = db.query(Employee).filter(Employee.is_active.is_(True)).all()
        known_aliases = db.query(EmployeeAlias).all()

        alias_to_emp = {a.alias.lower(): a.employee_id for a in known_aliases}
        emp_lookup = {e.id: e for e in known_employees}

        # Build candidate patterns to scan
        # 1. Employee IDs in text
        for id_match in self.employee_id_regex.finditer(full_text):
            raw_id = id_match.group(0)
            emp, status, method, conf, ev = self.resolve_single_query(db, raw_id, context_text=full_text)
            chunk_id = self._find_enclosing_chunk(id_match.start(), chunks)
            mention = EmployeeMention(
                id=str(uuid.uuid4()),
                document_id=document_id,
                chunk_id=chunk_id,
                original_text=raw_id,
                employee_id=emp.id if emp else None,
                resolution_status=status.value,
                resolution_method=method.value,
                confidence=conf,
                evidence=ev,
                start_pos=id_match.start(),
                end_pos=id_match.end(),
            )
            mentions.append(mention)

        # 2. Emails in text
        for email_match in self.email_regex.finditer(full_text):
            raw_email = email_match.group(0)
            emp, status, method, conf, ev = self.resolve_single_query(db, raw_email, context_text=full_text)
            chunk_id = self._find_enclosing_chunk(email_match.start(), chunks)
            mention = EmployeeMention(
                id=str(uuid.uuid4()),
                document_id=document_id,
                chunk_id=chunk_id,
                original_text=raw_email,
                employee_id=emp.id if emp else None,
                resolution_status=status.value,
                resolution_method=method.value,
                confidence=conf,
                evidence=ev,
                start_pos=email_match.start(),
                end_pos=email_match.end(),
            )
            mentions.append(mention)

        # 3. Known canonical names and aliases
        candidates_to_search = set()
        for e in known_employees:
            candidates_to_search.add(e.canonical_name)
            # Add first name if length >= 3
            parts = e.canonical_name.split()
            if len(parts) > 1 and len(parts[0]) >= 3:
                candidates_to_search.add(parts[0])
        for a in known_aliases:
            if len(a.alias) >= 3:
                candidates_to_search.add(a.alias)

        for cand_name in candidates_to_search:
            pattern = re.compile(rf'\b{re.escape(cand_name)}\b', re.IGNORECASE)
            for m in pattern.finditer(full_text):
                # Avoid overlapping with already matched spans
                if any(m.start() >= ex.start_pos and m.end() <= ex.end_pos for ex in mentions if ex.start_pos is not None):
                    continue

                chunk_id = self._find_enclosing_chunk(m.start(), chunks)
                chunk_context = next((c.text for c in chunks if c.id == chunk_id), full_text)
                emp, status, method, conf, ev = self.resolve_single_query(
                    db,
                    cand_name,
                    context_text=chunk_context,
                )

                mention = EmployeeMention(
                    id=str(uuid.uuid4()),
                    document_id=document_id,
                    chunk_id=chunk_id,
                    original_text=m.group(0),
                    employee_id=emp.id if emp else None,
                    resolution_status=status.value,
                    resolution_method=method.value,
                    confidence=conf,
                    evidence=ev,
                    start_pos=m.start(),
                    end_pos=m.end(),
                )
                mentions.append(mention)

        return mentions

    def _find_enclosing_chunk(self, char_pos: int, chunks: List[DocumentChunk]) -> Optional[str]:
        for chk in chunks:
            if chk.start_position is not None and chk.end_position is not None:
                if chk.start_position <= char_pos <= chk.end_position:
                    return chk.id
        return chunks[0].id if chunks else None


employee_resolver = EmployeeResolver()
