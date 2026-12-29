from datetime import date
import re
from difflib import SequenceMatcher

from jobfinder.models import Job

SENIOR_WORDS = {"senior", "sr", "lead", "staff", "principal", "architect", "director", "head", "manager"}
ROLE_TERMS = ("ai", "llm", "rag", "generative", "forward deployed")
GLOBAL_TERMS = ("worldwide", "work from anywhere", "anywhere in the world", "global applicants", "any country", "globally")
INDIA_TERMS = ("open to india", "hiring in india", "based in india", "india-based", "applicants in india", "candidates in india")

COUNTRY_ALIASES = {
    "united states": ("united states", "usa", "u.s.a.", "u.s.", "us"),
    "canada": ("canada",), "united kingdom": ("united kingdom", "uk", "u.k."),
    "australia": ("australia",), "singapore": ("singapore",),
    "malaysia": ("malaysia",), "new zealand": ("new zealand",), "india": ("india",),
}
RESTRICTION_CONTEXT = (
    "candidate location restrictions", "location restrictions", "location restriction",
    "country restriction", "eligible countries", "work authorization",
    "work authorisation", "right to work",
)
COUNTRY_ONLY_PATTERNS = [
    r"\b(?:us|u\.s\.|usa|u\.s\.a\.|united states|canada|uk|united kingdom|australia|singapore|malaysia|new zealand)\s+only\b",
    r"\b(?:applicants|candidates|employees)\s+(?:must\s+)?(?:be\s+)?(?:based|located|resident|reside)\s+in\s+(?:the\s+)?(?:us|united states|canada|uk|united kingdom|australia|singapore|malaysia|new zealand)\b",
    r"\bmust\s+reside\s+in\s+(?:the\s+)?(?:us|united states|canada|uk|united kingdom|australia|singapore|malaysia|new zealand)\b",
    r"\bnot\s+open\s+to\s+(?:applicants|candidates)\s+in\s+india\b",
    r"\b(?:india|indian)\s+(?:based\s+)?(?:applicants|candidates)\s+(?:are\s+)?not\s+(?:eligible|accepted)\b",
    r"\bmust\s+have\s+(?:the\s+)?(?:right|rights)\s+to\s+work\s+in\s+(?:the\s+)?(?:us|united states|canada|uk|united kingdom|australia|singapore|malaysia|new zealand)\b",
    r"\bwork\s+authori[sz]ation\s+in\s+(?:the\s+)?(?:us|united states|canada|uk|united kingdom|australia|singapore|malaysia|new zealand)\s+required\b",
]

def _combined_text(job: Job) -> str:
    return " ".join((job.location or "", job.eligibility_text or "", job.description or "")).lower()

def _has_term(text: str, terms) -> bool:
    return any(term in (text or "").lower() for term in terms)

def _country_present(text: str, country: str) -> bool:
    return any(
        re.search(rf"(?<![a-z]){re.escape(alias)}(?![a-z])", text, re.IGNORECASE)
        for alias in COUNTRY_ALIASES[country]
    )

def has_explicit_country_restriction(job: Job) -> bool:
    text = _combined_text(job)
    if any(re.search(p, text, re.IGNORECASE) for p in COUNTRY_ONLY_PATTERNS):
        return True
    if _has_term(text, GLOBAL_TERMS + INDIA_TERMS):
        return False
    context = _has_term(text, RESTRICTION_CONTEXT)
    listed = [country for country in COUNTRY_ALIASES if _country_present(text, country)]
    if context and listed:
        return "india" not in listed
    if re.search(r"\b(?:ca\s+and\s+us|us\s+and\s+ca|us\s*&\s*canada|canada\s*&\s*us)\s+only\b", text):
        return True
    return False

def eligibility_status(text: str) -> str:
    value = (text or "").lower()
    return "confirmed" if _has_term(value, GLOBAL_TERMS + INDIA_TERMS) else "unclear"

def _matches_any(text: str, terms) -> bool:
    text = (text or "").lower()
    for term in terms:
        escaped = re.escape(term.lower()).replace(r"\ ", r"\s+")
        if re.search(rf"(?<![a-z]){escaped}(?![a-z])", text):
            return True
    return False

def matches_region(job: Job, region: dict) -> bool:
    key = region.get("key", "india").lower()
    location_text = " ".join((job.location or "", job.eligibility_text or "")).lower()
    full_text = _combined_text(job)
    if key == "india":
        if _matches_any(full_text, GLOBAL_TERMS + INDIA_TERMS):
            return True
        country_only = {
            "usa", "united states", "canada", "uk", "united kingdom", "australia",
            "singapore", "malaysia", "new zealand", "italy", "germany", "france",
            "spain", "netherlands", "ireland", "japan", "uae", "saudi arabia", "qatar",
        }
        location = (job.location or "").lower().strip()
        if any(re.fullmatch(rf"(?:remote\s*[-:]\s*)?{re.escape(c)}(?:\s+only)?", location) for c in country_only):
            return False
        return bool(region.get("include_unclear_eligibility", True))
    if _matches_any(full_text, tuple(region.get("global_terms", GLOBAL_TERMS))):
        return True
    if _matches_any(full_text, tuple(region.get("india_eligibility_terms", INDIA_TERMS))):
        return True
    return _matches_any(location_text, tuple(region.get("location_terms", [])))

def is_senior_title(title: str) -> bool:
    words = set(re.findall(r"[a-z]+", (title or "").lower()))
    return bool(words & SENIOR_WORDS)

def is_senior_experience(text: str) -> bool:
    return bool(re.search(
        r"\b(senior|sr\.?|lead|staff|principal|architect|director|head|manager|vp|vice president)\b",
        (text or "").lower(),
    ))

def experience_max(text: str) -> int | None:
    value = (text or "").lower()
    if not value.strip():
        return None
    plus = re.search(r"\b(\d{1,2})\s*\+\s*(?:years?|yrs?)\b", value)
    if plus:
        minimum = int(plus.group(1))
        return 99 if minimum >= 4 else minimum
    range_match = re.search(r"\b(\d{1,2})\s*(?:-|to)\s*(\d{1,2})\s*(?:years?|yrs?)\b", value)
    if range_match:
        return int(range_match.group(2))
    numbers = re.findall(r"\b(\d{1,2})\s*(?:years?|yrs?)\b", value)
    return max((int(x) for x in numbers), default=None)

def title_matches(title: str, target_roles: list[str]) -> bool:
    t = (title or "").lower()
    return (
        any(role.lower() in t or SequenceMatcher(None, role.lower(), t).ratio() >= .68 for role in target_roles)
        or any(term in t for term in ROLE_TERMS)
    )

def filter_jobs(jobs: list[Job], profile: dict, region: dict, sent_ids: set[str], today: date | None = None) -> tuple[list[Job], dict]:
    today = today or date.today()
    stats = {
        "received": len(jobs), "not_remote": 0, "outside_region": 0, "too_old": 0,
        "senior_or_experience": 0, "role_mismatch": 0, "explicit_country_restriction": 0,
        "already_sent": 0, "duplicates": 0, "kept": 0,
    }
    kept, seen = [], []
    max_age = int(region.get("max_age_days", 14))
    max_experience = int(profile["candidate"]["experience_max_years"])
    for job in jobs:
        if not job.remote:
            stats["not_remote"] += 1
            continue
        if region.get("reject_explicit_country_restrictions", True) and has_explicit_country_restriction(job):
            stats["explicit_country_restriction"] += 1
            continue
        if not matches_region(job, region):
            stats["outside_region"] += 1
            continue
        if (today - job.posted_date).days > max_age:
            stats["too_old"] += 1
            continue
        exp_text = job.experience_required or ""
        exp_max = experience_max(exp_text)
        if is_senior_title(job.title) or is_senior_experience(exp_text) or (exp_max is not None and exp_max > max_experience):
            stats["senior_or_experience"] += 1
            continue
        if not title_matches(job.title, profile["target_roles"]):
            stats["role_mismatch"] += 1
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
