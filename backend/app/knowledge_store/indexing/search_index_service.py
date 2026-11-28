from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_

from backend.app.models.knowledge_store import (
    KnowledgeRecord,
    KnowledgeSearchIndex,
)
from backend.app.knowledge_store.schemas import (
    KnowledgeSearchQueryDTO,
    KnowledgeSearchResultDTO,
    KnowledgeRecordDTO,
)


class KnowledgeSearchIndexService:
    """
    Manages indexing and metadata-filtered search across the Knowledge Store.
    Provides fast, permission-aware lookup without external unmanaged search engines.
    """

    def __init__(self, db: Session):
        self.db = db

    def index_record(
        self,
        record: KnowledgeRecord,
        additional_keywords: Optional[List[str]] = None,
        entity_names: Optional[List[str]] = None,
    ) -> KnowledgeSearchIndex:
        """Creates or updates the search index entry for a KnowledgeRecord."""
        existing = (
            self.db.query(KnowledgeSearchIndex)
            .filter(KnowledgeSearchIndex.knowledge_record_id == record.id)
            .first()
        )

        search_tokens = [record.title, record.description or ""]
        if additional_keywords:
            search_tokens.extend(additional_keywords)
        if entity_names:
            search_tokens.extend(entity_names)

        searchable_text = " ".join([t for t in search_tokens if t]).lower()

        if existing:
            existing.title = record.title
            existing.searchable_text = searchable_text
            existing.entity_names = entity_names or []
            existing.project_id = record.project_id
            existing.classification = record.classification
            existing.record_type = record.record_type
            return existing
        else:
            new_idx = KnowledgeSearchIndex(
                knowledge_record_id=record.id,
                title=record.title,
                searchable_text=searchable_text,
                entity_names=entity_names or [],
                project_id=record.project_id,
                classification=record.classification,
                record_type=record.record_type,
            )
            self.db.add(new_idx)
            return new_idx

    def search(
        self,
        query: KnowledgeSearchQueryDTO,
        allowed_classifications: Optional[List[str]] = None,
    ) -> List[str]:
        """
        Executes a permission-filtered metadata and text search.
        Returns list of matching knowledge_record_id strings.
        """
        if allowed_classifications is None:
            allowed_classifications = ["PUBLIC", "INTERNAL", "CONFIDENTIAL", "RESTRICTED"]

        q_filter = [KnowledgeSearchIndex.classification.in_(allowed_classifications)]

        if query.record_type:
            q_filter.append(KnowledgeSearchIndex.record_type == query.record_type.value)

        if query.project_id:
            from backend.app.models.context import Project
            matching_prjs = (
                self.db.query(Project)
                .filter(
                    or_(
                        Project.id == query.project_id,
                        Project.project_code == query.project_id,
                        Project.canonical_name == query.project_id,
                    )
                )
                .all()
            )
            candidate_project_ids = {query.project_id}
            project_names = [query.project_id.lower()]
            for p in matching_prjs:
                candidate_project_ids.add(p.id)
                if p.project_code:
                    candidate_project_ids.add(p.project_code)
                    project_names.append(p.project_code.lower())
                if p.canonical_name:
                    candidate_project_ids.add(p.canonical_name)
                    project_names.append(p.canonical_name.lower())

            project_clauses = [KnowledgeSearchIndex.project_id.in_(list(candidate_project_ids))]
            for pname in set(project_names):
                project_clauses.append(KnowledgeSearchIndex.searchable_text.contains(pname))
                project_clauses.append(KnowledgeSearchIndex.title.ilike(f"%{pname}%"))

            q_filter.append(or_(*project_clauses))

        # Keyword matching on searchable_text or title with stop-word and punctuation filtering
        import re
        raw_terms = re.findall(r"[a-zA-Z0-9_\-]+", query.query_text.lower())
        STOP_WORDS = {
            "a", "an", "the", "is", "was", "are", "were", "be", "been", "being",
            "who", "what", "where", "when", "why", "how", "which", "whom", "whose",
            "for", "in", "of", "to", "at", "by", "from", "with", "about", "against",
            "between", "into", "through", "during", "before", "after", "above", "below",
            "up", "down", "on", "off", "over", "under", "again", "further", "then",
            "once", "here", "there", "all", "any", "both", "each", "few", "more",
            "most", "other", "some", "such", "no", "nor", "not", "only", "own",
            "same", "so", "than", "too", "very", "s", "t", "can", "will", "just",
            "don", "should", "now", "did", "do", "does"
        }
        meaningful_terms = [t for t in raw_terms if t not in STOP_WORDS and len(t) > 1]
        terms_to_match = meaningful_terms if meaningful_terms else raw_terms

        if terms_to_match:
            term_clauses = [
                or_(
                    KnowledgeSearchIndex.searchable_text.contains(term),
                    KnowledgeSearchIndex.title.ilike(f"%{term}%"),
                )
                for term in terms_to_match
            ]
            q_filter.append(or_(*term_clauses))

        indices = (
            self.db.query(KnowledgeSearchIndex)
            .filter(and_(*q_filter))
            .all()
        )

        def match_score(idx: KnowledgeSearchIndex) -> int:
            score = 0
            text = (idx.searchable_text or "") + " " + (idx.title or "").lower()
            for t in terms_to_match:
                if t in text:
                    score += 1
            return score

        indices.sort(key=match_score, reverse=True)
        paginated = indices[query.offset : query.offset + query.limit]

        return [idx.knowledge_record_id for idx in paginated]
