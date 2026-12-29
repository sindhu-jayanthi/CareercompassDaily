import re

from jobfinder.models import Job, MatchResult
from jobfinder.filters import eligibility_status


def _normalise_skill(skill: str) -> str:
    return re.sub(r"[^a-z0-9+#.]+", " ", (skill or "").lower()).strip()


def _contains_skill(text: str, skill: str) -> bool:
    value = _normalise_skill(skill)
    if not value:
        return False
    # Whole phrase/token matching avoids e.g. "AI" matching inside unrelated words.
    pattern = r"(?<![a-z0-9])" + re.escape(value).replace(r"\ ", r"\s+") + r"(?![a-z0-9])"
    return bool(re.search(pattern, _normalise_skill(text)))


def _title_relevance(title: str) -> int:
    t = (title or "").lower()

    # Agentic AI and agent-development roles are first-class targets.
    if any(term in t for term in (
        "agentic ai", "ai agent", "ai agents", "multi-agent",
        "multi agent", "agent engineer", "agent developer",
        "crewai", "langgraph",
    )):
        return 35
    if any(term in t for term in ("rag", "llm", "generative ai")):
        return 35
    if any(term in t for term in (
        "ai engineer", "ai developer", "machine learning engineer",
        "ml engineer", "ai application", "ai platform",
        "ai automation", "llm application",
    )):
        return 32
    if "forward deployed" in t or "ai solutions" in t:
        return 28
    if any(term in t for term in ("ai sales", "technical ai", "ai workflow")):
        return 20
    return 0


def score_job(job: Job, profile: dict) -> MatchResult:
    """Transparent deterministic relevance score; not an LLM judgement."""
    title = job.title or ""
    description = job.description or ""
    combined = f"{title} {description}"

    # Search keywords broaden matching, while the profile's skill list remains
    # the source of the matched-skills output.
    skills = profile.get("skills", [])
    search_keywords = profile.get("search_keywords", [])
    match_terms = list(dict.fromkeys([*skills, *search_keywords]))

    matched_terms = [term for term in match_terms if _contains_skill(combined, term)]
    matched = [skill for skill in skills if _contains_skill(combined, skill)]
    # Include search-only terms in evidence without duplicating profile skills.
    for term in search_keywords:
        if _contains_skill(combined, term) and not any(
            _normalise_skill(term) == _normalise_skill(existing) for existing in matched
        ):
            matched.append(term)

    missing = [
        skill for skill in ("FastAPI", "LangChain", "RAG", "PostgreSQL", "Docker")
        if not any(_normalise_skill(skill) == _normalise_skill(hit) for hit in matched)
    ][:3]

    title_points = _title_relevance(title)
    if title_points == 0:
        title_points = 8 if any(
            _contains_skill(title, term)
            for term in ("LLM", "RAG", "AI", "Agentic AI", "AI Agent")
        ) else 0

    # Cap skill contribution to prevent long descriptions / keyword stuffing
    # from overpowering title relevance.
    skill_points = min(30, len(matched_terms) * 5)
    status = eligibility_status(" ".join((job.location or "", job.eligibility_text or "")))
    eligibility_points = 5 if status == "confirmed" else 0

    score = min(100, 15 + title_points + skill_points + eligibility_points)
    reasons = []
    if title_points >= 35 and any(
        term in title.lower()
        for term in ("agent", "crewai", "langgraph")
    ):
        reasons.append("The job title directly aligns with Agentic AI or AI agent development.")
    elif title_points >= 28:
        reasons.append("The job title directly aligns with AI/LLM application engineering.")
    elif title_points >= 20:
        reasons.append("The title is relevant to AI solutions, automation or technical customer-facing work.")
    elif title_points:
        reasons.append("The title has a limited AI-related signal; review the responsibilities.")
    else:
        reasons.append("The job title has weak alignment with the target AI engineering roles.")

    if matched:
        reasons.append("Relevant skills/search terms found: " + ", ".join(matched[:8]) + ".")
    if status == "unclear":
        reasons.append("India hiring eligibility is not confirmed in the listing text.")

    agent_terms = {"agentic ai", "ai agents", "multi-agent systems", "crewai",
                   "langgraph", "agent orchestration", "mcp", "model context protocol"}
    if any(_normalise_skill(term) in {_normalise_skill(hit) for hit in matched} for term in agent_terms):
        resume_tip = (
            "Highlight your CrewAI multi-agent project and clearly distinguish "
            "hands-on workflow experience from Agentic AI/MCP topics currently being learned."
        )
    else:
        resume_tip = (
            "Highlight the conversational RAG application, retrieval design, "
            "FastAPI endpoints, PostgreSQL/pgvector and deployment work."
        )

    return MatchResult(
        score=score,
        reasons=reasons,
        matched_skills=matched,
        missing_skills=missing,
        eligibility=status,
        resume_tip=resume_tip,
    )


# Backwards-compatible name used by older pipeline code.
def mock_match(job: Job, profile: dict) -> MatchResult:
    return score_job(job, profile)
