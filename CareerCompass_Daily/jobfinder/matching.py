import re

from jobfinder.models import Job, MatchResult
from jobfinder.filters import eligibility_status


def _normalise_skill(skill: str) -> str:
    return re.sub(r"[^a-z0-9+#.]+", " ", (skill or "").lower()).strip()


def _contains_skill(text: str, skill: str) -> bool:
    value = _normalise_skill(skill)
    if not value:
        return False
    pattern = r"(?<![a-z0-9])" + re.escape(value).replace(r"\ ", r"\s+") + r"(?![a-z0-9])"
    return bool(re.search(pattern, _normalise_skill(text)))


def _title_relevance(title: str) -> int:
    t = (title or "").lower()
    if any(term in t for term in (
        "agentic ai", "ai agent", "ai agents", "multi-agent", "multi agent",
        "agent engineer", "agent developer", "crewai", "langgraph",
    )):
        return 35
    if any(term in t for term in ("rag", "llm", "generative ai")):
        return 35
    if any(term in t for term in (
        "ai engineer", "ai developer", "machine learning engineer", "ml engineer",
        "ai application", "ai platform", "ai automation", "llm application",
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
    combined = f"{title} {job.description or ''}"
    skills = profile.get("skills", []) or []
    learning = profile.get("learning_skills", []) or []
    keywords = profile.get("search_keywords", []) or []
    terms = list(dict.fromkeys([*skills, *learning, *keywords]))

    matched_terms = [term for term in terms if _contains_skill(combined, term)]
    matched = [skill for skill in skills if _contains_skill(combined, skill)]
    learning_matched = [skill for skill in learning if _contains_skill(combined, skill)]
    for term in keywords:
        if _contains_skill(combined, term) and not any(
            _normalise_skill(term) == _normalise_skill(hit)
            for hit in matched + learning_matched
        ):
            learning_matched.append(term)

    core_skills = profile.get("core_skills_for_matching", ["FastAPI", "LangChain", "RAG", "PostgreSQL", "Docker"])
    missing = [
        skill for skill in core_skills
        if not any(_normalise_skill(skill) == _normalise_skill(hit) for hit in matched)
        and not any(_normalise_skill(skill) == _normalise_skill(hit) for hit in learning)
    ][:3]

    title_points = _title_relevance(title)
    if title_points == 0 and any(_contains_skill(title, term) for term in ("LLM", "RAG", "AI", "Agentic AI", "AI Agent")):
        title_points = 8
    skill_points = min(30, len(matched_terms) * 5)
    status = eligibility_status(" ".join((job.location or "", job.eligibility_text or "")))
    score = min(100, 15 + title_points + skill_points + (5 if status == "confirmed" else 0))

    reasons = []
    lower_title = title.lower()
    if title_points >= 35 and any(term in lower_title for term in ("agent", "crewai", "langgraph")):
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
        reasons.append("Hands-on profile skills found: " + ", ".join(matched[:8]) + ".")
    if learning_matched:
        reasons.append("Learning/search-topic terms found: " + ", ".join(learning_matched[:8]) + ".")
    if status == "unclear":
        reasons.append("India hiring eligibility is not confirmed in the listing text.")

    agent_terms = {"agentic ai", "ai agents", "multi-agent systems", "crewai", "langgraph", "agent orchestration", "mcp", "model context protocol"}
    evidence = {_normalise_skill(x) for x in matched + learning_matched}
    if any(_normalise_skill(term) in evidence for term in agent_terms):
        tip = "Highlight your CrewAI multi-agent project and explain the agents, sequential workflow, LLM integration and implementation decisions."
    else:
        tip = "Highlight your conversational RAG application, hybrid retrieval, reranking, FastAPI endpoints and PostgreSQL/pgvector implementation."

    return MatchResult(
        score=score,
        reasons=reasons,
        matched_skills=matched + learning_matched,
        missing_skills=missing,
        eligibility=status,
        resume_tip=tip,
    )


def mock_match(job: Job, profile: dict) -> MatchResult:
    return score_job(job, profile)
