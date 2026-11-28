import re
from typing import Tuple, List, Optional
from backend.app.intelligence.enums import QueryIntent
from backend.app.intelligence.schemas import QueryPlanDTO
from backend.app.knowledge_store.enums import KnowledgeRecordType


class IntentClassifier:
    """
    Deterministic & Heuristic Intent Classifier for Layer 7 queries.
    Interprets natural language questions and maps them to specialized query intents.
    """

    @staticmethod
    def classify_intent(query_text: str) -> QueryPlanDTO:
        q = query_text.lower().strip()
        entities: List[str] = []
        projects: List[str] = []
        req_types: List[KnowledgeRecordType] = []
        requires_hist = False
        depth = 1

        # Extract project code patterns (e.g. PRJ-ATLAS, Project Titan, Apollo)
        prj_matches = re.findall(r"(prj-[a-z0-9_-]+|project\s+[a-z0-9_-]+|titan|apollo|atlas)", q)
        for pm in prj_matches:
            clean_p = pm.replace("project ", "").strip().upper()
            projects.append(clean_p)

        # 1. Rationale / Why
        if any(w in q for w in ["why did", "rationale", "reason for", "justification", "why was"]):
            intent = QueryIntent.DECISION_RATIONALE_QUERY
            req_types = [KnowledgeRecordType.DECISION, KnowledgeRecordType.RATIONALE, KnowledgeRecordType.CLAIM]

        # 2. Approval / Authority
        elif any(w in q for w in ["who approved", "approval", "authorized", "authority", "signed off"]):
            intent = QueryIntent.APPROVAL_QUERY
            req_types = [KnowledgeRecordType.DECISION, KnowledgeRecordType.ENTITY]

        # 3. Decision History / Reversal / Supersession
        elif any(w in q for w in ["history", "timeline", "reversed", "superseded", "previously decided", "what changed"]):
            intent = QueryIntent.DECISION_HISTORY_QUERY
            req_types = [KnowledgeRecordType.DECISION, KnowledgeRecordType.EVENT]
            requires_hist = True

        # 4. Ownership / Responsibility
        elif any(w in q for w in ["who owns", "owner of", "responsible for", "who leads", "who is the lead"]):
            intent = QueryIntent.OWNERSHIP_QUERY
            req_types = [KnowledgeRecordType.ENTITY, KnowledgeRecordType.CLAIM]

        # 5. Impact Analysis
        elif any(w in q for w in ["impact", "affect", "consequences", "depend on", "downstream"]):
            intent = QueryIntent.IMPACT_ANALYSIS_QUERY
            depth = 2

        # 6. Knowledge Gaps / Discoveries
        elif any(w in q for w in ["gap", "missing evidence", "discover", "unresolved"]):
            intent = QueryIntent.KNOWLEDGE_GAP_QUERY

        # 7. Conflicts / Contradictions
        elif any(w in q for w in ["conflict", "contradict", "dispute", "competing"]):
            intent = QueryIntent.CONFLICT_QUERY
            req_types = [KnowledgeRecordType.CLAIM, KnowledgeRecordType.DECISION]

        # 8. Project Status
        elif any(w in q for w in ["status of", "current status", "project progress", "state of"]):
            intent = QueryIntent.PROJECT_STATUS_QUERY
            req_types = [KnowledgeRecordType.CLAIM, KnowledgeRecordType.EVENT, KnowledgeRecordType.DECISION]

        # 9. Generic Decision Query
        elif any(w in q for w in ["decide", "decision", "choice", "chose", "selected"]):
            intent = QueryIntent.DECISION_QUERY
            req_types = [KnowledgeRecordType.DECISION]

        # 10. General Knowledge Query
        else:
            intent = QueryIntent.GENERAL_KNOWLEDGE_QUERY

        return QueryPlanDTO(
            intent=intent,
            entities_mentioned=entities,
            project_references=projects,
            required_record_types=req_types,
            graph_depth_needed=depth,
            requires_historical=requires_hist,
        )
