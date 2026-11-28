import re
from typing import List, Optional
from datetime import datetime, timezone, timedelta
from backend.app.intelligence.search.schemas import QueryUnderstandingDTO
from backend.app.intelligence.orchestration.intent_classifier import IntentClassifier
from backend.app.intelligence.enums import QueryIntent


class QueryUnderstandingEngine:
    """
    Query Understanding for Intelligence Search:
    Extracts query intent, keywords, named entities, projects, decision references,
    date expressions, and generates clarification suggestions when queries are ambiguous.
    """

    STOP_WORDS = {
        "a", "an", "the", "and", "or", "in", "on", "at", "to", "for", "of", "with",
        "by", "is", "are", "was", "were", "what", "which", "who", "whom", "why",
        "how", "did", "do", "does", "we", "our", "us", "about", "current", "latest"
    }

    @classmethod
    def analyze(cls, query_text: str) -> QueryUnderstandingDTO:
        clean_text = query_text.strip()
        lower_text = clean_text.lower()

        # 1. Intent Classification using Layer 7 IntentClassifier
        plan = IntentClassifier.classify_intent(clean_text)
        interpreted_intent = plan.intent.value

        # 2. Extract Keywords (excluding stopwords and punctuation)
        raw_words = re.findall(r"\b[a-zA-Z0-9_\-\.]{2,}\b", lower_text)
        keywords = [w for w in raw_words if w not in cls.STOP_WORDS]

        # 3. Detect Project References
        projects = list(plan.project_references)
        # Check additional patterns like PHOENIX, PRJ-101, ATLAS
        more_prjs = re.findall(r"\b(prj-[a-z0-9_-]+|project\s+[a-z0-9_-]+|phoenix|titan|apollo|atlas|orion)\b", lower_text)
        for p in more_prjs:
            clean_p = p.replace("project ", "").strip().upper()
            if clean_p not in projects:
                projects.append(clean_p)

        # 4. Detect Decision References (e.g., DEC-001, Decision #4)
        decision_matches = re.findall(r"\b(dec-[a-z0-9_-]+|decision\s+[0-9]+)\b", lower_text)
        decision_refs = [d.upper() for d in decision_matches]

        # 5. Detect Named Entities (e.g. employee names or capitalized phrases)
        entities = []
        name_matches = re.findall(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\b", clean_text)
        for nm in name_matches:
            if nm.upper() not in projects and nm.lower() not in cls.STOP_WORDS:
                entities.append(nm)

        # 6. Detect Date / Temporal Expressions
        date_expr = None
        is_historical = plan.requires_historical
        if "last quarter" in lower_text:
            date_expr = "LAST_QUARTER"
            is_historical = True
        elif "last year" in lower_text:
            date_expr = "LAST_YEAR"
            is_historical = True
        elif "previously" in lower_text or "former" in lower_text or "as of" in lower_text or "superseded" in lower_text:
            date_expr = "HISTORICAL"
            is_historical = True
        elif re.search(r"\b(20[12][0-9]|19[89][0-9])\b", lower_text):
            date_expr = re.search(r"\b(20[12][0-9]|19[89][0-9])\b", lower_text).group(0)

        # 7. Evidence Requirement
        requires_evidence = any(w in lower_text for w in [
            "evidence", "proof", "source", "document", "quote", "support", "citation", "verif"
        ])

        # 8. Clarification Suggestions if Query is ambiguous
        clarifications = []
        if len(keywords) <= 1 and not projects and not decision_refs:
            clarifications.append(f"Looking for decisions related to '{clean_text}'?")
            clarifications.append(f"Looking for employees or owners associated with '{clean_text}'?")
            clarifications.append(f"Search verified evidence and claims mentioning '{clean_text}'?")
        elif "budget" in lower_text and not projects:
            clarifications.append("Filter by a specific project (e.g. Project Phoenix, Project Titan)?")
        elif "delay" in lower_text and not projects:
            clarifications.append("Specify the target project to view root cause and decision history.")

        return QueryUnderstandingDTO(
            raw_query=clean_text,
            interpreted_intent=interpreted_intent,
            keywords=keywords,
            named_entities=entities,
            project_references=projects,
            decision_references=decision_refs,
            date_expression=date_expr,
            is_historical=is_historical,
            requires_evidence=requires_evidence,
            clarification_suggestions=clarifications,
        )
