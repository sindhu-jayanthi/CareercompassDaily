from datetime import date
import re
from difflib import SequenceMatcher

from jobfinder.models import Job

SENIOR_WORDS = {"senior", "sr.", "lead", "staff", "principal", "architect", "director"}
ROLE_TERMS = ("ai", "llm", "rag", "generative", "forward deployed")

# These patterns describe candidate-location or work-authorisation restrictions,
# not merely the employer's headquarters.
COUNTRY_ONLY_PATTERNS = [
    r"\b(us|u\.s\.|usa|u\.s\.a\.|united states)\s+only\b",
    r"\b(?:applicants|candidates|employees)\s+(?:must\s+)?(?:be\s+)?(?:based|located|resident|reside)\s+in\s+(?:the\s+)?(?:us|united states|australia|canada|uk|united kingdom)\b",
    r"\bmust\s+reside\s+in\s+(?:the\s+)?(?:us|united states|australia|canada|uk|united kingdom)\b",
    r"\bnot\s+open\s+to\s+(?:applicants|candidates)\s+in\s+india\b",
    r"\b(?:india|indian)\s+(?:based\s+)?(?:applicants|candidates)\s+(?:are\s+)?not\s+(?:eligible|accepted)\b",
    r"\bonly\s+(in\s+)?(the\s+)?(us|u\.s\.|usa|united states)\b",
    r"\b(remote|based|located|reside|residing)\s+(within|in)\s+(the\s+)?(us|u\.s\.|usa|united states)\s+only\b",
    r"\bmust\s+be\s+(based|located|resident)\s+in\s+(the\s+)?(us|u\.s\.|usa|united states)\b",
    r"\b(us|u\.s\.|usa|united states)\s+residents?\s+only\b",
    r"\b(uk|united kingdom|canada|australia|singapore|malaysia|new zealand)\s+only\b",
    r"\bmust\s+be\s+(based|located|resident)\s+in\s+(the\s+)?(uk|united kingdom|canada|australia|singapore|malaysia|new zealand)\b",
    r"\b(uk|united kingdom|canada|australia|singapore|malaysia|new zealand)\s+(citizens|citizenship|residents|residency)\s+only\b",
    r"\bmust\s+have\s+(the\s+)?(right|rights)\s+to\s+work\s+in\s+(the\s+)?(us|united states|uk|united kingdom|canada|australia|singapore|malaysia|new zealand)\b",
    r"\b(work|employment)\s+authori[sz]ation\s+in\s+(the\s+)?(us|united states|uk|united kingdom|canada|australia|singapore|malaysia|new zealand)\s+(is\s+)?required\b",
    r"\bnot\s+open\s+to\s+(applicants|candidates|employees)\s+in\s+india\b",
    r"\bindia\s+(applicants|candidates|residents)\s+not\s+eligible\b",
    r"\bcannot\s+hire\s+in\s+india\b",
    r"\bmust\s+reside\s+in\s+(the\s+)?(us|united states|uk|united kingdom|canada|australia|singapore|malaysia|new zealand)\b",
    r"\bremote\s*[-—:]?\s*(us|usa|united states|australia|canada|uk|united kingdom)\s+only\b",
    r"\bapplicants\s+must\s+reside\s+in\s+(us|usa|united states|australia|canada|uk|united kingdom)\b",
]

GLOBAL_TERMS = (
    "worldwide", "work from anywhere", "anywhere in the world",
    "global applicants", "any country", "globally",
)
INDIA_TERMS = (
    "open to india", "hiring in india", "based in india", "india-based",
    "applicants in india", "candidates in india",
)


def _combined_text(job: Job) -> str:
    return " ".join(
        (job.location or "", job.eligibility_text or "", job.description or "")
    ).lower()


def has_explicit_country_restriction(job: Job) -> bool:
    """Detect explicit candidate-country restrictions, including provider badges.

    Himalayas exposes locationRestrictions as a list. Its adapter places that
    list in eligibility_text, so a value such as "Canada, United States" must
    be treated as restricted unless India or worldwide eligibility is explicit.
    """
    text = _combined_text(job)
    if any(re.search(pattern, text, flags=re.IGNORECASE) for pattern in COUNTRY_ONLY_PATTERNS):
        return True

    # Structured provider restriction strings often look like "CA and US only",
    # "Canada, United States", or "United States, Canada".
    restricted_country_aliases = (
        "united states", "usa", "u.s.", "us", "canada", "australia",
        "united kingdom", "uk", "singapore", "malaysia", "new zealand",
    )
    has_india_or_global = any(term in text for term in GLOBAL_TERMS + INDIA_TERMS)
    restriction_context = any(term in text for term in (
        "candidate location restrictions", "location restriction",
        "country restriction", "eligible countries", "ca and us only",
        "us and canada only", "canada and us only",
    ))
    if restriction_context and not has_india_or_global:
        return True
    if re.search(r"\b(?:ca\s+and\s+us|us\s+and\s+ca)\s+only\b", text) and not has_india_or_global:
        return True
    # Explicit list in a provider's candidate-location field.
    if "candidate location restrictions:" in text and not has_india_or_global:
        countries = [c for c in restricted_country_aliases if re.search(rf"(?<![a-z]){re.escape(c)}(?![a-z])", text)]
        if countries and not re.search(r"\bindia\b", text):
            return True
    return False


def eligibility_status(text: str) -> str:
    value = (text or "").lower()
    if any(term in value for term in GLOBAL_TERMS + INDIA_TERMS):
        return "confirmed"
    return "unclear"


def _matches_any(text: str, terms: list[str] | tuple[str, ...]) -> bool:
    for term in terms:
        escaped = re.escape(term.lower()).replace(r"\ ", r"\s+")
        if re.search(rf"(?<![a-z]){escaped}(?![a-z])", text):
            return True
    return False


def matches_region(job: Job, region: dict) -> bool:
    """Match the job's stated market; this does not itself confirm India eligibility."""
    key = region.get("key", "india")
    location_text = " ".join((job.location or "", job.eligibility_text or "")).lower()
    full_text = _combined_text(job)

    if _matches_any(full_text, tuple(region.get("global_terms", GLOBAL_TERMS))):
        return True

    if _matches_any(
        full_text, tuple(region.get("india_eligibility_terms", INDIA_TERMS))
    ):
        return True

    if _matches_any(location_text, tuple(region.get("location_terms", []))):
        return True

    # India's run intentionally keeps remote vacancies with unclear country
    # eligibility for manual review. Other regional runs require a region match.
    return key == "india" and region.get("include_unclear_eligibility", True)


def is_senior_title(title: str) -> bool:
    words = set(re.findall(r"[a-z.]+", title.lower()))
    return bool(words & SENIOR_WORDS)


def experience_max(text: str) -> int | None:
    value = (text or "").lower()
    if not value.strip():
        return None

    plus = re.search(r"\b(\d{1,2})\s*\+\s*(?:years?|yrs?)\b", value)
    if plus:
        minimum = int(plus.group(1))
        return 99 if minimum >= 4 else minimum

    range_match = re.search(
        r"\b(\d{1,2})\s*(?:-|to)\s*(\d{1,2})\s*(?:years?|yrs?)\b",
        value,
    )
    if range_match:
        return int(range_match.group(2))

    numbers = [int(x) for x in re.findall(r"\b\d{1,2}\b", value)]
    return max(numbers) if numbers else None


def title_matches(title: str, target_roles: list[str]) -> bool:
    t = title.lower()
    return (
        any(role.lower() in t or SequenceMatcher(None, role.lower(), t).ratio() >= .68
            for role in target_roles)
        or any(term in t for term in ROLE_TERMS)
    )


def filter_jobs(
    jobs: list[Job],
    profile: dict,
    region: dict,
    sent_ids: set[str],
    today: date | None = None,
) -> tuple[list[Job], dict]:
    today = today or date.today()
    stats = {
        "received": len(jobs),
        "not_remote": 0,
        "outside_region": 0,
        "too_old": 0,
        "senior_or_experience": 0,
        "role_mismatch": 0,
        "explicit_country_restriction": 0,
        "already_sent": 0,
        "duplicates": 0,
        "kept": 0,
    }
    kept: list[Job] = []
    seen: list[Job] = []
    max_age = int(region.get("max_age_days", 14))

    for job in jobs:
        if not job.remote:
            stats["not_remote"] += 1
            continue
        if not matches_region(job, region):
            stats["outside_region"] += 1
            continue
        if (today - job.posted_date).days > max_age:
            stats["too_old"] += 1
            continue

        exp_max = experience_max(job.experience_required)
        if is_senior_title(job.title) or (
            exp_max is not None
            and exp_max > profile["candidate"]["experience_max_years"]
        ):
            stats["senior_or_experience"] += 1
            continue
        if not title_matches(job.title, profile["target_roles"]):
            stats["role_mismatch"] += 1
            continue
        if region.get("reject_explicit_country_restrictions", True) and has_explicit_country_restriction(job):
            stats["explicit_country_restriction"] += 1
            continue
        if job.id in sent_ids:
            stats["already_sent"] += 1
            continue

        duplicate = False
        for prior in seen:
            same_company = job.company.lower().strip() == prior.company.lower().strip()
            title_sim = SequenceMatcher(None, job.title.lower(), prior.title.lower()).ratio()
            loc_sim = SequenceMatcher(None, job.location.lower(), prior.location.lower()).ratio()
            if same_company and title_sim >= .82 and loc_sim >= .65:
                duplicate = True
                break
        if duplicate:
            stats["duplicates"] += 1
            continue

        seen.append(job)
        kept.append(job)

    stats["kept"] = len(kept)
    return kept, stats
