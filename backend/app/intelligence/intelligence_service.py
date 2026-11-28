import uuid
import time
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session

from backend.app.intelligence.enums import QueryIntent, UncertaintyStatus
from backend.app.intelligence.schemas import (
    IntelligenceQueryRequest,
    Layer7IntelligenceResponse,
    CitationDTO,
)
from backend.app.intelligence.orchestration.intent_classifier import IntentClassifier
from backend.app.intelligence.retrieval.knowledge_retrieval_service import KnowledgeRetrievalService
from backend.app.intelligence.decisions.decision_intelligence_service import DecisionIntelligenceService
from backend.app.intelligence.projects.project_intelligence_service import ProjectIntelligenceService
from backend.app.intelligence.organization.organizational_intelligence_service import OrganizationalIntelligenceService
from backend.app.intelligence.impact.impact_analysis_service import ImpactAnalysisService
from backend.app.intelligence.knowledge_discovery.knowledge_discovery_service import KnowledgeDiscoveryService
from backend.app.intelligence.answering.contextual_answer_service import ContextualAnswerService
from backend.app.intelligence.evaluation.answer_quality_evaluator import AnswerQualityEvaluator
from backend.app.knowledge_store.enums import KnowledgeRecordType


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class IntelligenceService:
    """
    Master Intelligence Orchestrator for Layer 7:
    Routes incoming queries, retrieves authorized records from Layer 6,
    invokes specialized intelligence sub-engines, builds verified citations,
    and returns the standardized Layer7IntelligenceResponse.
    """

    def __init__(self, db: Session):
        self.db = db
        self.retrieval_service = KnowledgeRetrievalService(db)
        self.search_service = self.retrieval_service.search_service
        self.decision_service = DecisionIntelligenceService(db)
        self.project_service = ProjectIntelligenceService(db)
        self.org_service = OrganizationalIntelligenceService(db)
        self.impact_service = ImpactAnalysisService(db)
        self.discovery_service = KnowledgeDiscoveryService(db)
        self.answer_service = ContextualAnswerService(db)

    def execute_query(
        self,
        request: IntelligenceQueryRequest,
        caller_role: str = "INTERNAL_USER",
        caller_user_id: Optional[str] = None,
    ) -> Layer7IntelligenceResponse:
        start_time = time.time()
        query_id = str(uuid.uuid4())
        query_text = request.query_text

        # 1. Query Understanding & Intent Classification
        query_plan = IntentClassifier.classify_intent(query_text)
        intent = query_plan.intent

        # 2. Hybrid Retrieval from Layer 6
        target_id = request.target_record_id
        if not target_id and query_plan.project_references:
            target_id = query_plan.project_references[0]

        records = self.retrieval_service.retrieve_records(
            query_text=query_text,
            project_id=request.project_id or (query_plan.project_references[0] if query_plan.project_references else None),
            target_record_id=target_id,
            as_of_date=request.as_of_date,
            caller_role=caller_role,
            limit=20,
        )

        citations = self.retrieval_service.retrieve_citations(records, caller_role=caller_role)
        citations = citations[:request.max_citations]

        structured_results: Dict[str, Any] = {}
        services_invoked: List[str] = ["KnowledgeRetrievalService"]
        unresolved_questions: List[str] = []

        # 3. Route to Specialized Intelligence Engines
        if intent in [QueryIntent.DECISION_QUERY, QueryIntent.DECISION_HISTORY_QUERY, QueryIntent.APPROVAL_QUERY, QueryIntent.DECISION_RATIONALE_QUERY]:
            services_invoked.append("DecisionIntelligenceService")
            target_dec = target_id or (records[0].id if records and records[0].record_type == KnowledgeRecordType.DECISION.value else query_text)
            try:
                dec_resp = self.decision_service.analyze_decision(target_dec, caller_role=caller_role)
                structured_results["decision_analysis"] = dec_resp.model_dump()
                citations.extend(dec_resp.evidence_citations)
                unresolved_questions.extend(dec_resp.unresolved_questions)

                # Compose answer
                answer = (
                    f"Decision '{dec_resp.title}' is currently {dec_resp.stated_status}. "
                    f"Authority verification status: {dec_resp.authority_status} "
                    f"(Approver: {dec_resp.approver_canonical_id or 'Not specified'}). "
                    f"Rationales: {', '.join(dec_resp.rationales[:2])}."
                )
                uncertainty = UncertaintyStatus.CONFIDENTLY_SUPPORTED if dec_resp.is_authority_verified else UncertaintyStatus.REQUIRES_HUMAN_REVIEW
            except Exception:
                # Fall back to general synthesis
                answer, uncertainty, unresolved = self.answer_service.generate_answer(query_text, records, citations, intent)
                unresolved_questions.extend(unresolved)

        elif intent in [QueryIntent.PROJECT_STATUS_QUERY, QueryIntent.PROJECT_HISTORY_QUERY]:
            services_invoked.append("ProjectIntelligenceService")
            target_prj = query_plan.project_references[0] if query_plan.project_references else (request.project_id or query_text)
            try:
                prj_resp = self.project_service.analyze_project(target_prj, caller_role=caller_role)
                structured_results["project_analysis"] = prj_resp.model_dump()
                citations.extend(prj_resp.evidence_citations)
                answer = (
                    f"Project {prj_resp.canonical_name} ({prj_resp.project_code}) is {prj_resp.status}. "
                    f"Lead: {prj_resp.ownership.get('lead')}. "
                    f"Decisions on record: {len(prj_resp.decisions)}. "
                    f"Active milestones: {len(prj_resp.milestones)}."
                )
                uncertainty = UncertaintyStatus.CONFIDENTLY_SUPPORTED
            except Exception:
                answer, uncertainty, unresolved = self.answer_service.generate_answer(query_text, records, citations, intent)
                unresolved_questions.extend(unresolved)

        elif intent == QueryIntent.OWNERSHIP_QUERY:
            services_invoked.append("OrganizationalIntelligenceService")
            target_ent = target_id or (records[0].title if records else query_text)
            try:
                org_resp = self.org_service.analyze_entity(target_ent, caller_role=caller_role)
                structured_results["organizational_analysis"] = org_resp.model_dump()
                citations.extend(org_resp.evidence_citations)
                answer = (
                    f"Organizational ownership for {org_resp.canonical_name}: "
                    f"Role/Department: {org_resp.current_role_or_dept}. "
                    f"Projects owned: {', '.join(org_resp.ownerships) if org_resp.ownerships else 'None'}. "
                    f"Verified responsibilities: {len(org_resp.responsibilities_history)}."
                )
                uncertainty = UncertaintyStatus.CONFIDENTLY_SUPPORTED
            except Exception:
                answer, uncertainty, unresolved = self.answer_service.generate_answer(query_text, records, citations, intent)
                unresolved_questions.extend(unresolved)

        elif intent == QueryIntent.IMPACT_ANALYSIS_QUERY:
            services_invoked.append("ImpactAnalysisService")
            target_root = target_id or (records[0].id if records else query_text)
            try:
                impact_resp = self.impact_service.analyze_impact(target_root, max_depth=query_plan.graph_depth_needed, caller_role=caller_role)
                structured_results["impact_analysis"] = impact_resp.model_dump()
                citations.extend(impact_resp.evidence_citations)
                answer = impact_resp.impact_summary
                uncertainty = UncertaintyStatus.CONFIDENTLY_SUPPORTED
            except Exception:
                answer, uncertainty, unresolved = self.answer_service.generate_answer(query_text, records, citations, intent)
                unresolved_questions.extend(unresolved)

        elif intent == QueryIntent.KNOWLEDGE_GAP_QUERY:
            services_invoked.append("KnowledgeDiscoveryService")
            disc_resp = self.discovery_service.discover_insights(caller_role=caller_role)
            structured_results["knowledge_discovery"] = disc_resp.model_dump()
            answer = f"Knowledge discovery identified {disc_resp.total_discoveries} active gaps, unresolved decisions, or policy contradictions."
            uncertainty = UncertaintyStatus.REQUIRES_HUMAN_REVIEW

        else:
            services_invoked.append("ContextualAnswerService")
            answer, uncertainty, unresolved = self.answer_service.generate_answer(query_text, records, citations, intent)
            unresolved_questions.extend(unresolved)

        # Deduplicate citations
        seen_cits = set()
        unique_citations: List[CitationDTO] = []
        for c in citations:
            key = (c.record_id, c.quoted_text)
            if key not in seen_cits:
                seen_cits.add(key)
                unique_citations.append(c)

        # 4. Evaluation Metrics
        latency = time.time() - start_time
        metrics = AnswerQualityEvaluator.evaluate(
            answer=answer,
            citations=unique_citations,
            latency_seconds=latency,
        )

        return Layer7IntelligenceResponse(
            query_id=query_id,
            original_query=query_text,
            interpreted_intent=intent,
            answer=answer,
            structured_results=structured_results,
            knowledge_record_ids=[r.id for r in records],
            evidence_citations=unique_citations,
            validation_context={"records_evaluated": len(records), "quality_metrics": metrics.model_dump()},
            temporal_context={"as_of_date": request.as_of_date.isoformat() if request.as_of_date else None},
            uncertainty_status=uncertainty,
            unresolved_questions=unresolved_questions,
            services_invoked=services_invoked,
            retrieval_metadata={"records_retrieved": len(records), "citations_count": len(unique_citations)},
            model_metadata={"mode": "deterministic_grounded_synthesis", "version": "7.0.0"},
            generated_at=utc_now(),
        )
