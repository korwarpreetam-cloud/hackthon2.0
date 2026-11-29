import time
import uuid
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any, Set, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, desc, asc

from backend.app.models.knowledge_store import (
    KnowledgeRecord,
    KnowledgeEvidenceLink,
    KnowledgeConflict,
)
from backend.app.models.document import Document, DocumentChunk
from backend.app.models.context import Employee, Project, DocumentAccessPolicy
from backend.app.models.normalization import CanonicalDecision, CanonicalEntity
from backend.app.models.saved_search import SavedSearch
from backend.app.knowledge_store.access.knowledge_access_service import KnowledgeAccessService
from backend.app.knowledge_store.temporal.temporal_knowledge_service import TemporalKnowledgeService
from backend.app.knowledge_store.relationship_store.knowledge_graph_service import KnowledgeGraphService
from backend.app.intelligence.search.schemas import (
    SearchMode,
    SearchSortBy,
    SearchFiltersDTO,
    QueryUnderstandingDTO,
    SearchResultItemDTO,
    ContradictionClusterDTO,
    IntelligenceSearchRequest,
    IntelligenceSearchResponse,
    SearchFilterOptionsDTO,
    SearchSuggestionsResponse,
    SavedSearchCreateDTO,
    SavedSearchUpdateDTO,
    SavedSearchDTO,
)
from backend.app.intelligence.search.query_understanding import QueryUnderstandingEngine


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class IntelligenceSearchService:
    """
    Enterprise Intelligence Search Engine for Layer 7 & Layer 8:
    Multi-modal, permission-governed organizational search with evidence provenance,
    contradiction awareness, bitemporal historical queries, and saved searches.
    """

    def __init__(self, db: Session):
        self.db = db
        self.access_service = KnowledgeAccessService(db)
        self.temporal_service = TemporalKnowledgeService(db)
        self.graph_service = KnowledgeGraphService(db)

    def search(
        self,
        request: IntelligenceSearchRequest,
        caller_role: str = "INTERNAL_USER",
        caller_user_id: Optional[str] = None,
    ) -> IntelligenceSearchResponse:
        start_time = time.time()
        search_id = str(uuid.uuid4())
        allowed_classes = self.access_service.get_allowed_classifications(caller_role)

        # 1. Query Understanding
        understanding = QueryUnderstandingEngine.analyze(request.query)

        # Merge request as_of_date or filter as_of_date
        effective_as_of = request.as_of_date
        filters = request.filters or SearchFiltersDTO()
        if filters.as_of_date and not effective_as_of:
            effective_as_of = filters.as_of_date

        # 2. Multi-Strategy Candidate Retrieval
        candidates: Dict[str, SearchResultItemDTO] = {}

        # 2a. Search Knowledge Records (Layer 6)
        kr_results = self._search_knowledge_records(
            query=request.query,
            understanding=understanding,
            filters=filters,
            search_mode=request.search_mode,
            effective_as_of=effective_as_of,
            allowed_classes=allowed_classes,
            caller_role=caller_role,
        )
        for item in kr_results:
            candidates[item.id] = item

        # 2b. Search Documents & Chunks (Layer 1)
        if not filters.record_types or "DOCUMENT" in filters.record_types or "EVIDENCE" in filters.record_types or request.search_mode in [SearchMode.KEYWORD, SearchMode.EVIDENCE, SearchMode.HYBRID]:
            doc_results = self._search_documents_and_chunks(
                query=request.query,
                understanding=understanding,
                filters=filters,
                search_mode=request.search_mode,
                allowed_classes=allowed_classes,
                caller_role=caller_role,
                caller_user_id=caller_user_id,
            )
            for item in doc_results:
                candidates[item.id] = item

        # 2c. Search Canonical Decisions (Layer 4/5)
        if not filters.record_types or "DECISION" in filters.record_types or request.search_mode in [SearchMode.ENTITY_AWARE, SearchMode.HYBRID]:
            dec_results = self._search_decisions(
                query=request.query,
                understanding=understanding,
                filters=filters,
                allowed_classes=allowed_classes,
            )
            for item in dec_results:
                if item.id not in candidates:
                    candidates[item.id] = item

        # 2d. Search Organizational Entities (Employees & Projects)
        if not filters.record_types or any(t in filters.record_types for t in ["EMPLOYEE", "PROJECT"]):
            ent_results = self._search_entities(
                query=request.query,
                understanding=understanding,
                filters=filters,
            )
            for item in ent_results:
                if item.id not in candidates:
                    candidates[item.id] = item

        # 3. Enrich Candidates with Evidence, Lineage, and Connected Entities
        enriched_list = self._enrich_candidates(list(candidates.values()))

        # 4. Contradiction Detection and Linking
        contradictions, enriched_list = self._process_contradictions(enriched_list, allowed_classes)

        # 5. Apply Quality and Temporal Filters
        filtered_list = self._apply_quality_filters(enriched_list, filters)

        # 6. Score and Rank Results
        ranked_list = self._rank_results(
            items=filtered_list,
            query=request.query,
            understanding=understanding,
            sort_by=request.sort_by,
            sort_order=request.sort_order,
        )

        # 7. Pagination
        total_results = len(ranked_list)
        page = max(1, request.page)
        page_size = max(1, min(100, request.page_size))
        total_pages = (total_results + page_size - 1) // page_size if total_results > 0 else 1
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        paged_results = ranked_list[start_idx:end_idx]

        # 8. Uncertainty Summary
        uncertainty_summary = self._calculate_uncertainty_summary(paged_results, contradictions)

        # 9. Search Refinement Suggestions
        suggestions = list(understanding.clarification_suggestions)
        if not paged_results:
            suggestions.append(f"Try searching with mode 'KEYWORD' or broader terms.")
            if filters.project_id:
                suggestions.append("Try clearing the project filter to search organization-wide.")

        elapsed_ms = round((time.time() - start_time) * 1000, 2)

        return IntelligenceSearchResponse(
            search_id=search_id,
            query=request.query,
            search_mode=request.search_mode.value,
            query_understanding=understanding,
            applied_filters=filters,
            results=paged_results,
            total_results=total_results,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            has_more=end_idx < total_results,
            execution_duration_ms=elapsed_ms,
            uncertainty_summary=uncertainty_summary,
            contradictions_detected=contradictions,
            suggestions=suggestions,
        )

    # ---------------------------------------------------------
    # Retrieval Methods
    # ---------------------------------------------------------

    def _search_knowledge_records(
        self,
        query: str,
        understanding: QueryUnderstandingDTO,
        filters: SearchFiltersDTO,
        search_mode: SearchMode,
        effective_as_of: Optional[datetime],
        allowed_classes: List[str],
        caller_role: str,
    ) -> List[SearchResultItemDTO]:
        items: List[SearchResultItemDTO] = []

        q = self.db.query(KnowledgeRecord).filter(
            KnowledgeRecord.classification.in_(allowed_classes)
        )

        # Enforce quarantine boundary
        if caller_role not in ["ADMIN", "SYSTEM", "SECURITY_OFFICER"]:
            q = q.filter(KnowledgeRecord.is_quarantined == False)

        # Historical bitemporal slice
        if effective_as_of or search_mode == SearchMode.HISTORICAL:
            target_date = effective_as_of or utc_now()
            q = q.filter(
                and_(
                    KnowledgeRecord.effective_from <= target_date,
                    or_(
                        KnowledgeRecord.effective_to == None,
                        KnowledgeRecord.effective_to > target_date,
                    ),
                )
            )
        elif not filters.include_superseded:
            q = q.filter(KnowledgeRecord.lifecycle_status != "SUPERSEDED")

        # Project filter
        if filters.project_id:
            q = q.filter(KnowledgeRecord.project_id == filters.project_id)
        elif understanding.project_references:
            # Check if matching project code exists
            matched_p = self.db.query(Project).filter(
                or_(
                    Project.project_code.in_(understanding.project_references),
                    Project.canonical_name.in_(understanding.project_references),
                )
            ).first()
            if matched_p:
                q = q.filter(or_(
                    KnowledgeRecord.project_id == matched_p.id,
                    KnowledgeRecord.project_id == matched_p.project_code,
                    KnowledgeRecord.title.ilike(f"%{matched_p.project_code}%"),
                ))

        # Record types filter
        if filters.record_types:
            kr_types = [t for t in filters.record_types if t in ["DECISION", "CLAIM", "EVENT", "RATIONALE", "ENTITY"]]
            if kr_types:
                q = q.filter(KnowledgeRecord.record_type.in_(kr_types))

        # Decision status filter
        if filters.decision_status:
            q = q.filter(KnowledgeRecord.lifecycle_status == filters.decision_status)

        # Validation status filter
        if filters.validation_status:
            q = q.filter(KnowledgeRecord.validation_status == filters.validation_status)

        # Date range filter
        if filters.date_from:
            q = q.filter(KnowledgeRecord.recorded_at >= filters.date_from)
        if filters.date_to:
            q = q.filter(KnowledgeRecord.recorded_at <= filters.date_to)

        # Query matching based on SearchMode
        clean_q = query.strip()
        search_terms = understanding.keywords or [clean_q]

        if search_mode == SearchMode.KEYWORD:
            # Exact phrase or strict token containment
            text_filters = [KnowledgeRecord.title.ilike(f"%{clean_q}%")]
            if KnowledgeRecord.description is not None:
                text_filters.append(KnowledgeRecord.description.ilike(f"%{clean_q}%"))
            for term in search_terms[:5]:
                text_filters.append(KnowledgeRecord.title.ilike(f"%{term}%"))
            q = q.filter(or_(*text_filters))
        else:
            # Semantic / Entity / Hybrid search
            conditions = []
            for term in search_terms[:5]:
                conditions.append(KnowledgeRecord.title.ilike(f"%{term}%"))
                conditions.append(KnowledgeRecord.canonical_identifier.ilike(f"%{term}%"))
                if KnowledgeRecord.description is not None:
                    conditions.append(KnowledgeRecord.description.ilike(f"%{term}%"))
            if conditions:
                q = q.filter(or_(*conditions))

        records = q.limit(60).all()

        for r in records:
            matched_terms = [t for t in search_terms if t.lower() in (r.title or "").lower() or t.lower() in (r.description or "").lower()]
            explanation = self._generate_explanation(r, matched_terms, search_mode)

            auth_status = None
            if r.record_type == "DECISION":
                kd = r.decision_detail
                if kd:
                    auth_status = (
                        "VERIFIED"
                        if (kd.stated_status == "APPROVED" and kd.authority_status in ("AUTHORIZED_APPROVER", "VERIFIED"))
                        else kd.authority_status
                    )
                else:
                    if r.lifecycle_status == "PROPOSED":
                        auth_status = "APPROVER_AUTHORITY_UNVERIFIED"
                    elif r.lifecycle_status == "APPROVED" and (r.confidence_score or 0) >= 0.8:
                        auth_status = "VERIFIED"
                    else:
                        auth_status = "UNVERIFIED"

            items.append(
                SearchResultItemDTO(
                    id=r.id,
                    result_type=r.record_type,
                    title=r.title,
                    snippet=r.description or r.title,
                    highlighted_terms=matched_terms,
                    relevance_score=0.9 if matched_terms else 0.7,
                    relevance_explanation=explanation,
                    source_document_id=r.source_document_id,
                    classification=r.classification,
                    validation_status=r.validation_status,
                    uncertainty_status="CONFIDENTLY_SUPPORTED" if r.validation_status == "SUPPORTED" else "REQUIRES_HUMAN_REVIEW",
                    has_contradiction=r.validation_status == "CONTRADICTED",
                    is_superseded=r.lifecycle_status == "SUPERSEDED",
                    valid_at=r.effective_from,
                    asserted_at=r.recorded_at,
                    authority_status=auth_status,
                )
            )

        return items

    def _search_documents_and_chunks(
        self,
        query: str,
        understanding: QueryUnderstandingDTO,
        filters: SearchFiltersDTO,
        search_mode: SearchMode,
        allowed_classes: List[str],
        caller_role: str,
        caller_user_id: Optional[str],
    ) -> List[SearchResultItemDTO]:
        items: List[SearchResultItemDTO] = []
        clean_q = query.strip()
        search_terms = understanding.keywords or [clean_q]

        # Query Document chunks with joined Document
        chunk_query = (
            self.db.query(DocumentChunk, Document)
            .join(Document, DocumentChunk.document_id == Document.id)
            .filter(Document.is_archived == False)
        )

        if filters.document_type:
            chunk_query = chunk_query.filter(Document.source_type == filters.document_type.upper())

        # Match text
        text_conds = [Document.title.ilike(f"%{clean_q}%"), DocumentChunk.text.ilike(f"%{clean_q}%")]
        for term in search_terms[:4]:
            text_conds.append(DocumentChunk.text.ilike(f"%{term}%"))
            text_conds.append(Document.title.ilike(f"%{term}%"))

        chunk_query = chunk_query.filter(or_(*text_conds))
        candidates = chunk_query.limit(40).all()

        for chunk, doc in candidates:
            # Check RBAC access policy for Document
            try:
                self.access_service.check_document_access(
                    document_id=doc.id,
                    caller_role=caller_role,
                    caller_user_id=caller_user_id,
                )
            except Exception:
                continue  # Hard security gate: skip unauthorized documents

            # Excerpt snippet around matched term
            snippet, matched = self._extract_snippet(chunk.text, search_terms)

            doc_classification = "INTERNAL"
            pol = self.db.query(DocumentAccessPolicy).filter(DocumentAccessPolicy.document_id == doc.id).first()
            if pol and pol.classification:
                doc_classification = pol.classification

            char_offsets = None
            if chunk.start_position is not None and chunk.end_position is not None:
                char_offsets = {"start": chunk.start_position, "end": chunk.end_position}
            elif chunk.text:
                char_offsets = {"start": 0, "end": len(chunk.text)}

            items.append(
                SearchResultItemDTO(
                    id=f"chunk_{chunk.id}",
                    result_type="EVIDENCE" if search_mode == SearchMode.EVIDENCE else "DOCUMENT",
                    title=f"{doc.title} (Page {chunk.page_number or 1})",
                    snippet=snippet,
                    highlighted_terms=matched,
                    relevance_score=0.85 if matched else 0.65,
                    relevance_explanation=f"Matches source document text in {doc.original_filename}",
                    source_document_id=doc.id,
                    source_document_name=doc.title,
                    source_chunk_id=chunk.id,
                    page_number=chunk.page_number or 1,
                    char_offsets=char_offsets,
                    exact_quote=chunk.text[:300] if search_mode == SearchMode.EVIDENCE else None,
                    classification=doc_classification,
                    validation_status="SUPPORTED",
                    uncertainty_status="CONFIDENTLY_SUPPORTED",
                    valid_at=doc.recorded_at or doc.created_at,
                    asserted_at=doc.created_at,
                )
            )

        return items

    def _search_decisions(
        self,
        query: str,
        understanding: QueryUnderstandingDTO,
        filters: SearchFiltersDTO,
        allowed_classes: List[str],
    ) -> List[SearchResultItemDTO]:
        items: List[SearchResultItemDTO] = []
        clean_q = query.strip()
        search_terms = understanding.keywords or [clean_q]

        dec_query = self.db.query(CanonicalDecision).filter(
            CanonicalDecision.classification.in_(allowed_classes)
        )

        if filters.decision_status:
            dec_query = dec_query.filter(CanonicalDecision.stated_status == filters.decision_status)

        conds = [
            CanonicalDecision.title.ilike(f"%{clean_q}%"),
            CanonicalDecision.canonical_decision_text.ilike(f"%{clean_q}%"),
        ]
        for term in search_terms[:4]:
            conds.append(CanonicalDecision.title.ilike(f"%{term}%"))
            conds.append(CanonicalDecision.canonical_decision_text.ilike(f"%{term}%"))

        dec_query = dec_query.filter(or_(*conds))
        decisions = dec_query.limit(25).all()

        for d in decisions:
            matched = [t for t in search_terms if t.lower() in d.title.lower() or t.lower() in (d.canonical_decision_text or "").lower()]
            items.append(
                SearchResultItemDTO(
                    id=f"decision_{d.id}",
                    result_type="DECISION",
                    title=d.title,
                    snippet=d.canonical_decision_text or d.title,
                    highlighted_terms=matched,
                    relevance_score=0.92 if matched else 0.75,
                    relevance_explanation=f"Canonical organizational decision with status: {d.stated_status}",
                    classification=d.classification,
                    validation_status="SUPPORTED" if d.resolution_status == "RESOLVED" else "REQUIRES_HUMAN_REVIEW",
                    uncertainty_status="CONFIDENTLY_SUPPORTED" if d.stated_status == "APPROVED" else "REQUIRES_HUMAN_REVIEW",
                    is_superseded=d.stated_status == "SUPERSEDED" or bool(d.previous_decision_id),
                    valid_at=d.decided_date,
                    asserted_at=d.created_at,
                    authority_status="VERIFIED" if d.stated_status in ["APPROVED", "FINAL"] else "UNVERIFIED",
                )
            )

        return items

    def _search_entities(
        self,
        query: str,
        understanding: QueryUnderstandingDTO,
        filters: SearchFiltersDTO,
    ) -> List[SearchResultItemDTO]:
        items: List[SearchResultItemDTO] = []
        clean_q = query.strip()
        search_terms = understanding.keywords or [clean_q]

        # Employees
        if not filters.record_types or "EMPLOYEE" in filters.record_types:
            emp_q = self.db.query(Employee).filter(Employee.is_active == True)
            emp_conds = [
                Employee.canonical_name.ilike(f"%{clean_q}%"),
                Employee.email.ilike(f"%{clean_q}%"),
                Employee.role_title.ilike(f"%{clean_q}%"),
            ]
            for term in search_terms[:3]:
                emp_conds.append(Employee.canonical_name.ilike(f"%{term}%"))
            emp_q = emp_q.filter(or_(*emp_conds))
            for emp in emp_q.limit(10).all():
                items.append(
                    SearchResultItemDTO(
                        id=f"emp_{emp.id}",
                        result_type="EMPLOYEE",
                        title=f"{emp.canonical_name} ({emp.role_title or 'Employee'})",
                        snippet=f"Department: {emp.department or 'General'} | Email: {emp.email}",
                        highlighted_terms=[t for t in search_terms if t.lower() in emp.canonical_name.lower()],
                        relevance_score=0.88,
                        relevance_explanation="Organizational member and decision authority record",
                        classification="INTERNAL",
                        validation_status="SUPPORTED",
                        uncertainty_status="CONFIDENTLY_SUPPORTED",
                        valid_at=emp.created_at,
                        asserted_at=emp.created_at,
                    )
                )

        # Projects
        if not filters.record_types or "PROJECT" in filters.record_types:
            prj_q = self.db.query(Project).filter(Project.is_active == True)
            prj_conds = [
                Project.canonical_name.ilike(f"%{clean_q}%"),
                Project.project_code.ilike(f"%{clean_q}%"),
                Project.description.ilike(f"%{clean_q}%"),
            ]
            for term in search_terms[:3]:
                prj_conds.append(Project.canonical_name.ilike(f"%{term}%"))
                prj_conds.append(Project.project_code.ilike(f"%{term}%"))
            prj_q = prj_q.filter(or_(*prj_conds))
            for prj in prj_q.limit(10).all():
                items.append(
                    SearchResultItemDTO(
                        id=f"prj_{prj.id}",
                        result_type="PROJECT",
                        title=f"{prj.canonical_name} ({prj.project_code})",
                        snippet=prj.description or f"Project {prj.project_code} in department {prj.department}",
                        highlighted_terms=[t for t in search_terms if t.lower() in prj.canonical_name.lower() or t.lower() in prj.project_code.lower()],
                        relevance_score=0.9,
                        relevance_explanation=f"Organizational project portfolio with active status: {prj.status}",
                        classification="INTERNAL",
                        validation_status="SUPPORTED",
                        uncertainty_status="CONFIDENTLY_SUPPORTED",
                        valid_at=prj.created_at,
                        asserted_at=prj.created_at,
                    )
                )

        return items

    # ---------------------------------------------------------
    # Enrichment & Provenance
    # ---------------------------------------------------------

    def _enrich_candidates(self, items: List[SearchResultItemDTO]) -> List[SearchResultItemDTO]:
        rec_ids = [item.id for item in items if not item.id.startswith(("chunk_", "decision_", "emp_", "prj_"))]

        if not rec_ids:
            return items

        # Fetch evidence links for KnowledgeRecords
        ev_links = (
            self.db.query(KnowledgeEvidenceLink, Document)
            .join(Document, KnowledgeEvidenceLink.source_document_id == Document.id)
            .filter(KnowledgeEvidenceLink.knowledge_record_id.in_(rec_ids))
            .all()
        )

        ev_map: Dict[str, Tuple[KnowledgeEvidenceLink, Document]] = {}
        for ev, doc in ev_links:
            if ev.knowledge_record_id not in ev_map:
                ev_map[ev.knowledge_record_id] = (ev, doc)

        for item in items:
            if item.id in ev_map:
                ev, doc = ev_map[item.id]
                item.source_document_id = doc.id
                item.source_document_name = doc.title
                item.source_chunk_id = ev.source_chunk_id
                item.exact_quote = ev.quoted_text
                item.relevance_explanation += f" — Grounded in evidence from '{doc.title}'."

        return items

    def _process_contradictions(
        self,
        items: List[SearchResultItemDTO],
        allowed_classes: List[str],
    ) -> Tuple[List[ContradictionClusterDTO], List[SearchResultItemDTO]]:
        item_id_set = {item.id for item in items}
        clusters: List[ContradictionClusterDTO] = []

        if not item_id_set:
            return clusters, items

        # Find conflicts in KnowledgeConflict
        conflicts = (
            self.db.query(KnowledgeConflict)
            .filter(
                or_(
                    KnowledgeConflict.primary_record_id.in_(list(item_id_set)),
                    KnowledgeConflict.conflicting_record_id.in_(list(item_id_set)),
                )
            )
            .all()
        )

        item_map = {item.id: item for item in items}
        cluster_records: Dict[str, Set[str]] = {}

        for c in conflicts:
            p_id = c.primary_record_id
            s_id = c.conflicting_record_id

            # Flag both items
            if p_id in item_map:
                item_map[p_id].has_contradiction = True
                item_map[p_id].uncertainty_status = "CONFLICTING_EVIDENCE"
                item_map[p_id].conflicting_record_ids.append(s_id)
                item_map[p_id].contradiction_summary = c.temporal_evolution_explanation or f"Conflict in category: {c.conflict_category}"
            if s_id in item_map:
                item_map[s_id].has_contradiction = True
                item_map[s_id].uncertainty_status = "CONFLICTING_EVIDENCE"
                item_map[s_id].conflicting_record_ids.append(p_id)
                item_map[s_id].contradiction_summary = c.temporal_evolution_explanation or f"Conflict in category: {c.conflict_category}"

            cid = f"cluster_{min(p_id, s_id)}_{max(p_id, s_id)}"
            if cid not in cluster_records:
                cluster_records[cid] = set()
            cluster_records[cid].add(p_id)
            cluster_records[cid].add(s_id)

            # Build cluster DTO
            recs_in_cluster = [item_map[rid] for rid in [p_id, s_id] if rid in item_map]
            clusters.append(
                ContradictionClusterDTO(
                    cluster_id=cid,
                    title=f"Conflict in {c.conflict_category}",
                    description=c.temporal_evolution_explanation or f"Conflicting organizational evidence identified between records {p_id} and {s_id}.",
                    records=recs_in_cluster,
                    conflict_type=c.conflict_category,
                    severity="HIGH" if c.is_genuine_contradiction else "MEDIUM",
                )
            )

        return clusters, list(item_map.values())

    # ---------------------------------------------------------
    # Quality & Ranking
    # ---------------------------------------------------------

    def _apply_quality_filters(
        self,
        items: List[SearchResultItemDTO],
        filters: SearchFiltersDTO,
    ) -> List[SearchResultItemDTO]:
        out = []
        for item in items:
            if filters.verified_only and item.validation_status != "SUPPORTED":
                continue
            if filters.requires_review_only and item.uncertainty_status != "REQUIRES_HUMAN_REVIEW":
                continue
            if filters.has_conflicts_only and not item.has_contradiction:
                continue
            if filters.insufficient_evidence_only and item.uncertainty_status != "INSUFFICIENT_EVIDENCE":
                continue
            out.append(item)
        return out

    def _rank_results(
        self,
        items: List[SearchResultItemDTO],
        query: str,
        understanding: QueryUnderstandingDTO,
        sort_by: SearchSortBy,
        sort_order: str,
    ) -> List[SearchResultItemDTO]:
        clean_q = query.lower()
        search_terms = [t.lower() for t in understanding.keywords]

        for item in items:
            score = item.relevance_score
            title_lower = item.title.lower()
            snippet_lower = item.snippet.lower()

            # Exact query phrase boost
            if clean_q in title_lower:
                score += 0.35
            elif clean_q in snippet_lower:
                score += 0.20

            # Matched keyword density
            matched_count = sum(1 for t in search_terms if t in title_lower or t in snippet_lower)
            score += matched_count * 0.08

            # Decision or Evidence authority boost
            if item.authority_status == "VERIFIED":
                score += 0.15
            if item.validation_status == "SUPPORTED":
                score += 0.10
            elif item.validation_status == "CONTRADICTED":
                score -= 0.05

            item.relevance_score = min(1.0, round(score, 3))

        # Sorting
        reverse = (sort_order.lower() == "desc")
        if sort_by == SearchSortBy.DATE_DESC:
            items.sort(key=lambda x: x.valid_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        elif sort_by == SearchSortBy.DATE_ASC:
            items.sort(key=lambda x: x.valid_at or datetime.max.replace(tzinfo=timezone.utc), reverse=False)
        elif sort_by == SearchSortBy.AUTHORITY:
            items.sort(key=lambda x: (1 if x.authority_status == "VERIFIED" else 0, x.relevance_score), reverse=True)
        else:
            # Default: relevance score
            items.sort(key=lambda x: x.relevance_score, reverse=reverse)

        return items

    # ---------------------------------------------------------
    # Helper Methods
    # ---------------------------------------------------------

    def _extract_snippet(self, text: str, terms: List[str], max_len: int = 240) -> Tuple[str, List[str]]:
        matched: List[str] = []
        lower = text.lower()
        best_pos = -1

        for t in terms:
            pos = lower.find(t.lower())
            if pos != -1:
                matched.append(t)
                if best_pos == -1 or pos < best_pos:
                    best_pos = pos

        if best_pos == -1:
            snippet = text[:max_len].strip() + ("..." if len(text) > max_len else "")
            return snippet, matched

        start = max(0, best_pos - 60)
        end = min(len(text), start + max_len)
        prefix = "..." if start > 0 else ""
        suffix = "..." if end < len(text) else ""
        snippet = prefix + text[start:end].strip() + suffix
        return snippet, matched

    def _generate_explanation(self, record: KnowledgeRecord, matched_terms: List[str], mode: SearchMode) -> str:
        parts = []
        if matched_terms:
            parts.append(f"Contains matching terms: {', '.join(matched_terms[:3])}")
        if record.record_type == "DECISION":
            parts.append("Directly records an organizational decision")
        elif record.record_type == "CLAIM":
            parts.append("Factual organizational claim")
        if mode == SearchMode.HISTORICAL:
            parts.append("Valid in requested historical timeframe")
        if record.validation_status == "SUPPORTED":
            parts.append("Evidence verified")

        return "; ".join(parts) if parts else "Relevant organizational knowledge record"

    def _calculate_uncertainty_summary(
        self,
        results: List[SearchResultItemDTO],
        contradictions: List[ContradictionClusterDTO],
    ) -> str:
        if not results:
            return "No matching organizational knowledge found (INSUFFICIENT_EVIDENCE)."
        if contradictions:
            return f"Found {len(contradictions)} active contradiction cluster(s). Both viewpoints are displayed with evidence."
        unverified = sum(1 for r in results if r.validation_status != "SUPPORTED")
        if unverified > len(results) // 2:
            return "Results contain unverified claims or decisions requiring human review."
        return "Results are confidently supported by verifiable document evidence."

    # ---------------------------------------------------------
    # Metadata & Suggestions
    # ---------------------------------------------------------

    def get_filter_options(self) -> SearchFilterOptionsDTO:
        projects = self.db.query(Project.id, Project.project_code, Project.canonical_name).filter(Project.is_active == True).all()
        departments = self.db.query(Employee.department).filter(Employee.department != None).distinct().all()

        return SearchFilterOptionsDTO(
            projects=[{"id": p.id, "code": p.project_code, "name": p.canonical_name} for p in projects],
            departments=sorted([d[0] for d in departments if d[0]]),
            record_types=["ALL", "DECISION", "CLAIM", "DOCUMENT", "PROJECT", "EMPLOYEE", "EVENT", "EVIDENCE"],
            decision_statuses=["APPROVED", "REJECTED", "PENDING", "SUPERSEDED"],
            validation_statuses=["SUPPORTED", "CONTRADICTED", "REQUIRES_HUMAN_REVIEW", "UNVERIFIED"],
            search_modes=[m.value for m in SearchMode],
        )

    def get_suggestions(
        self,
        query: str,
        caller_role: str = "INTERNAL_USER",
    ) -> SearchSuggestionsResponse:
        clean = query.strip()
        suggestions = []
        rec_mode = "HYBRID"
        allowed_classes = self.access_service.get_allowed_classifications(caller_role)

        if clean:
            # Check projects
            prjs = self.db.query(Project.canonical_name, Project.project_code).filter(
                or_(
                    Project.canonical_name.ilike(f"%{clean}%"),
                    Project.project_code.ilike(f"%{clean}%"),
                )
            ).limit(3).all()
            for p in prjs:
                suggestions.append(f"Decisions for {p.canonical_name} ({p.project_code})")
                suggestions.append(f"Timeline of {p.project_code}")

            # Check decisions (Filtered by caller authorization clearance)
            decs = (
                self.db.query(CanonicalDecision.title)
                .filter(
                    CanonicalDecision.title.ilike(f"%{clean}%"),
                    CanonicalDecision.classification.in_(allowed_classes),
                )
                .limit(2)
                .all()
            )
            for d in decs:
                suggestions.append(f"Evidence for '{d.title}'")

            # Check mode recommendations
            lower = clean.lower()
            if any(w in lower for w in ["who approved", "decision", "policy"]):
                rec_mode = "ENTITY_AWARE"
            elif any(w in lower for w in ["quote", "evidence", "citation"]):
                rec_mode = "EVIDENCE"
            elif any(w in lower for w in ["history", "previous", "quarter"]):
                rec_mode = "HISTORICAL"

        return SearchSuggestionsResponse(
            query=clean,
            suggestions=suggestions[:6],
            recommended_mode=rec_mode,
        )

    # ---------------------------------------------------------
    # Saved Searches Persistence
    # ---------------------------------------------------------

    def create_saved_search(
        self,
        payload: SavedSearchCreateDTO,
        owner_user_id: str,
    ) -> SavedSearchDTO:
        filters_dict = payload.filters.model_dump(mode="json") if payload.filters else {}
        item = SavedSearch(
            id=str(uuid.uuid4()),
            owner_user_id=owner_user_id,
            name=payload.name,
            query_text=payload.query_text,
            search_mode=payload.search_mode.value,
            filters=filters_dict,
            sharing_scope=payload.sharing_scope,
            created_at=utc_now(),
            updated_at=utc_now(),
        )
        self.db.add(item)
        self.db.commit()
        self.db.refresh(item)
        return SavedSearchDTO(
            id=item.id,
            owner_user_id=item.owner_user_id,
            name=item.name,
            query_text=item.query_text,
            search_mode=item.search_mode,
            filters=item.filters,
            sharing_scope=item.sharing_scope,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )

    def list_saved_searches(self, user_id: str) -> List[SavedSearchDTO]:
        items = (
            self.db.query(SavedSearch)
            .filter(
                or_(
                    SavedSearch.owner_user_id == user_id,
                    SavedSearch.sharing_scope == "ORGANIZATION",
                )
            )
            .order_by(desc(SavedSearch.updated_at))
            .all()
        )
        return [
            SavedSearchDTO(
                id=i.id,
                owner_user_id=i.owner_user_id,
                name=i.name,
                query_text=i.query_text,
                search_mode=i.search_mode,
                filters=i.filters,
                sharing_scope=i.sharing_scope,
                created_at=i.created_at,
                updated_at=i.updated_at,
            )
            for i in items
        ]

    def get_saved_search(self, saved_id: str, user_id: str) -> Optional[SavedSearchDTO]:
        item = self.db.query(SavedSearch).filter(SavedSearch.id == saved_id).first()
        if not item:
            return None
        # Enforce authorization
        if item.owner_user_id != user_id and item.sharing_scope != "ORGANIZATION":
            return None

        return SavedSearchDTO(
            id=item.id,
            owner_user_id=item.owner_user_id,
            name=item.name,
            query_text=item.query_text,
            search_mode=item.search_mode,
            filters=item.filters,
            sharing_scope=item.sharing_scope,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )

    def get_result_by_id(
        self,
        result_id: str,
        caller_role: str = "INTERNAL_USER",
        caller_user_id: Optional[str] = None,
    ) -> Optional[SearchResultItemDTO]:
        """Directly retrieves a search result item by its ID with full authorization checks."""
        allowed_classes = self.access_service.get_allowed_classifications(caller_role)

        # 1. Document Chunk
        if result_id.startswith("chunk_"):
            raw_chunk_id = result_id.replace("chunk_", "")
            chunk_doc = (
                self.db.query(DocumentChunk, Document)
                .join(Document, DocumentChunk.document_id == Document.id)
                .filter(DocumentChunk.id == raw_chunk_id)
                .first()
            )
            if not chunk_doc:
                return None
            chunk, doc = chunk_doc
            try:
                self.access_service.check_document_access(doc.id, caller_role, caller_user_id)
            except Exception:
                return None

            return SearchResultItemDTO(
                id=result_id,
                result_type="DOCUMENT",
                title=f"{doc.title} (Page {chunk.page_number or 1})",
                snippet=chunk.text,
                relevance_score=1.0,
                relevance_explanation=f"Direct retrieval from source document '{doc.title}'",
                source_document_id=doc.id,
                source_document_name=doc.title,
                source_chunk_id=chunk.id,
                page_number=chunk.page_number,
                char_offsets={"start": chunk.start_position, "end": chunk.end_position},
                exact_quote=chunk.text,
                valid_at=doc.recorded_at or doc.created_at,
                asserted_at=doc.created_at,
            )

        # 2. Canonical Decision
        if result_id.startswith("decision_"):
            dec_id = result_id.replace("decision_", "")
            d = self.db.query(CanonicalDecision).filter(CanonicalDecision.id == dec_id).first()
            if not d or d.classification not in allowed_classes:
                return None
            return SearchResultItemDTO(
                id=result_id,
                result_type="DECISION",
                title=d.title,
                snippet=d.canonical_decision_text or d.title,
                relevance_score=1.0,
                relevance_explanation="Direct canonical decision retrieval",
                classification=d.classification,
                validation_status="SUPPORTED",
                uncertainty_status="CONFIDENTLY_SUPPORTED" if d.stated_status == "APPROVED" else "REQUIRES_HUMAN_REVIEW",
                valid_at=d.decided_date,
                asserted_at=d.created_at,
                authority_status="VERIFIED" if d.stated_status in ["APPROVED", "FINAL"] else "UNVERIFIED",
            )

        # 3. Employee
        if result_id.startswith("emp_"):
            emp_id = result_id.replace("emp_", "")
            emp = self.db.query(Employee).filter(Employee.id == emp_id).first()
            if not emp:
                return None
            return SearchResultItemDTO(
                id=result_id,
                result_type="EMPLOYEE",
                title=f"{emp.canonical_name} ({emp.role_title or 'Employee'})",
                snippet=f"Department: {emp.department or 'General'} | Email: {emp.email}",
                relevance_score=1.0,
                relevance_explanation="Direct employee entity record",
                classification="INTERNAL",
            )

        # 4. Project
        if result_id.startswith("prj_"):
            prj_id = result_id.replace("prj_", "")
            prj = self.db.query(Project).filter(Project.id == prj_id).first()
            if not prj:
                return None
            return SearchResultItemDTO(
                id=result_id,
                result_type="PROJECT",
                title=f"{prj.canonical_name} ({prj.project_code})",
                snippet=prj.description or f"Project {prj.project_code}",
                relevance_score=1.0,
                relevance_explanation="Direct project record",
                classification="INTERNAL",
            )

        # 5. KnowledgeRecord
        kr = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.id == result_id).first()
        if not kr:
            return None
        if kr.classification not in allowed_classes:
            return None
        if kr.is_quarantined and caller_role not in ["ADMIN", "SYSTEM", "SECURITY_OFFICER"]:
            return None

        enriched = self._enrich_candidates([
            SearchResultItemDTO(
                id=kr.id,
                result_type=kr.record_type,
                title=kr.title,
                snippet=kr.description or kr.title,
                relevance_score=1.0,
                relevance_explanation="Direct knowledge record retrieval",
                source_document_id=kr.source_document_id,
                classification=kr.classification,
                validation_status=kr.validation_status,
                uncertainty_status="CONFIDENTLY_SUPPORTED" if kr.validation_status == "SUPPORTED" else "REQUIRES_HUMAN_REVIEW",
                is_superseded=kr.lifecycle_status == "SUPERSEDED",
                valid_at=kr.effective_from,
                asserted_at=kr.recorded_at,
            )
        ])
        return enriched[0] if enriched else None

    def delete_saved_search(self, saved_id: str, user_id: str) -> bool:
        item = self.db.query(SavedSearch).filter(SavedSearch.id == saved_id).first()
        if not item:
            return False
        # Only the owner can delete
        if item.owner_user_id != user_id:
            return False
        self.db.delete(item)
        self.db.commit()
        return True
