"""Public remote-job feed adapters for CareerCompass AI.

Adapters retrieve public listings only. They do not apply, contact employers,
or send email. Provider payloads are untrusted and normalised into Job.
"""
from __future__ import annotations

import asyncio
import html
import logging
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlparse

import httpx

from jobfinder.models import Job

log = logging.getLogger("jobfinder.sources.live")

TIMEOUT = httpx.Timeout(20.0, connect=7.0)
USER_AGENT = "CareerCompassAI/0.2 (public job-feed client)"
HEADERS = {"User-Agent": USER_AGENT, "Accept": "application/json, application/rss+xml, application/xml, text/xml"}


def _clean(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return ", ".join(str(x) for x in value if x)
    if isinstance(value, dict):
        return ", ".join(f"{k}: {v}" for k, v in value.items() if v)
    return re.sub(r"\s+", " ", html.unescape(str(value))).strip()


def _plain_text(value: Any) -> str:
    text = _clean(value)
    text = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _posted_date(value: Any) -> date:
    if not value:
        return date.today()
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value, tz=timezone.utc).date()
        except (OverflowError, OSError, ValueError):
            return date.today()
    raw = str(value).strip()
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).date()
    except ValueError:
        pass
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return date.today()


def _rss_date(value: Any) -> date:
    raw = _clean(value)
    if raw:
        try:
            parsed = parsedate_to_datetime(raw)
            return parsed.date()
        except (TypeError, ValueError, OverflowError):
            pass
    return _posted_date(raw)


def _safe_url(value: Any) -> str:
    url = _clean(value)
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ""
    return url


def _job_id(source: str, value: Any, url: str) -> str:
    raw = _clean(value) or url
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", raw).strip("-").lower()
    return f"{source}-{slug[:100]}"


def _is_remote(text: str) -> bool:
    value = (text or "").lower()
    if any(term in value for term in ("hybrid", "on-site", "onsite", "office based", "office-based")):
        return False
    return True


def _normalise_remotive(item: dict[str, Any]) -> Job | None:
    url = _safe_url(item.get("url"))
    title = _clean(item.get("title"))
    company = _clean(item.get("company_name"))
    if not url or not title or not company:
        return None
    location = _clean(item.get("candidate_required_location")) or "Remote — location not specified"
    description = _plain_text(item.get("description"))
    eligibility = _clean(item.get("candidate_required_location")) or "Remote; candidate eligibility not specified"
    return Job(
        id=_job_id("remotive", item.get("id"), url), title=title, company=company,
        location=location, remote=_is_remote(f"{location} {description[:500]}"),
        eligibility_text=eligibility, experience_required="",
        salary=_clean(item.get("salary")) or None,
        posted_date=_posted_date(item.get("publication_date")), apply_url=url,
        source="Remotive", hiring_model="Not specified", description=description[:12000],
    )


def _normalise_remoteok(item: dict[str, Any]) -> Job | None:
    url = _safe_url(item.get("url")) or _safe_url(item.get("apply_url"))
    title = _clean(item.get("position"))
    company = _clean(item.get("company"))
    if not url or not title or not company:
        return None
    location = _clean(item.get("location")) or "Remote — location not specified"
    tags = _clean(item.get("tags"))
    description = _plain_text(item.get("description"))
    return Job(
        id=_job_id("remoteok", item.get("id"), url), title=title, company=company,
        location=location, remote=_is_remote(f"{location} {description[:500]}"),
        eligibility_text=f"{location}. {tags}", experience_required="",
        salary=_clean(item.get("salary")) or None,
        posted_date=_posted_date(item.get("date")), apply_url=url,
        source="RemoteOK", hiring_model="Not specified", description=description[:12000],
    )


def _normalise_himalayas(item: dict[str, Any]) -> Job | None:
    url = _safe_url(item.get("applicationLink"))
    title = _clean(item.get("title"))
    company = _clean(item.get("companyName"))
    if not url or not title or not company:
        return None

    restrictions = item.get("locationRestrictions") or []
    if isinstance(restrictions, str):
        restrictions = [restrictions]
    restrictions_text = _clean(restrictions)
    timezone_restrictions = item.get("timezoneRestrictions") or []
    timezone_text = _clean(timezone_restrictions)
    if restrictions_text or timezone_text:
        location = restrictions_text or "Remote — timezone restricted"
        eligibility = f"Candidate location restrictions: {restrictions_text or 'not specified'}"
        if timezone_text:
            eligibility += f"; timezone restrictions: {timezone_text}"
    else:
        location = "Worldwide remote"
        eligibility = "Worldwide remote; no country or timezone restriction listed"

    seniority = _clean(item.get("seniority"))
    description = _plain_text(item.get("description") or item.get("excerpt"))
    excerpt = _plain_text(item.get("excerpt"))
    full_description = " ".join(x for x in (excerpt, description) if x)
    salary_parts = []
    if item.get("minSalary") is not None:
        salary_parts.append(str(item["minSalary"]))
    if item.get("maxSalary") is not None:
        salary_parts.append(str(item["maxSalary"]))
    salary = " - ".join(salary_parts)
    if salary and item.get("currency"):
        salary += f" {item['currency']}"
    return Job(
        id=_job_id("himalayas", item.get("guid") or item.get("id"), url),
        title=title, company=company, location=location, remote=True,
        eligibility_text=eligibility, experience_required=seniority,
        salary=salary or None, posted_date=_posted_date(item.get("pubDate")),
        apply_url=url, source="Himalayas",
        hiring_model=_clean(item.get("employmentType")) or "Not specified",
        description=full_description[:12000],
    )


def _normalise_jobicy(item: dict[str, Any]) -> Job | None:
    url = _safe_url(item.get("url"))
    title = _clean(item.get("jobTitle"))
    company = _clean(item.get("companyName"))
    if not url or not title or not company:
        return None

    geo = _clean(item.get("jobGeo")) or "Remote — eligibility not specified"
    eligibility = (
        "Worldwide remote; no region restriction listed"
        if geo.lower() in {"anywhere", "worldwide", "anywhere in the world"}
        else f"Candidate location eligibility: {geo}"
    )
    description = _plain_text(item.get("jobDescription") or item.get("jobExcerpt"))
    salary = ""
    if item.get("salaryMin") is not None or item.get("salaryMax") is not None:
        low = _clean(item.get("salaryMin"))
        high = _clean(item.get("salaryMax"))
        salary = f"{low} - {high}".strip(" -")
        currency = _clean(item.get("salaryCurrency"))
        period = _clean(item.get("salaryPeriod"))
        if currency:
            salary += f" {currency}"
        if period:
            salary += f" / {period}"

    return Job(
        id=_job_id("jobicy", item.get("id") or item.get("jobSlug"), url),
        title=title, company=company, location=geo, remote=True,
        eligibility_text=eligibility, experience_required=_clean(item.get("jobLevel")),
        salary=salary or None, posted_date=_posted_date(item.get("pubDate")),
        apply_url=url, source="Jobicy",
        hiring_model=_clean(item.get("jobType")) or "Not specified",
        description=description[:12000],
    )


def _normalise_arbeitnow(item: dict[str, Any]) -> Job | None:
    url = _safe_url(item.get("url"))
    title = _clean(item.get("title"))
    company = _clean(item.get("company_name"))
    if not url or not title or not company:
        return None
    location = _clean(item.get("location")) or "Europe — location not specified"
    description = _plain_text(item.get("description"))
    tags = _clean(item.get("tags"))
    job_types = _clean(item.get("job_types"))
    return Job(
        id=_job_id("arbeitnow", item.get("slug"), url),
        title=title, company=company, location=location,
        remote=bool(item.get("remote")) and _is_remote(f"{location} {description[:500]}"),
        eligibility_text=f"{location}. {tags}", experience_required=job_types,
        salary=None, posted_date=_posted_date(item.get("created_at")),
        apply_url=url, source="Arbeitnow",
        hiring_model=job_types or "Not specified", description=description[:12000],
    )


def _normalise_wwr_item(item: ET.Element) -> Job | None:
    def child_text(name: str) -> str:
        node = item.find(name)
        return _clean(node.text if node is not None else "")

    title_raw = child_text("title")
    url = _safe_url(child_text("link"))
    description = _plain_text(child_text("description"))
    guid = child_text("guid") or url
    if not title_raw or not url:
        return None

    # WWR item titles are commonly formatted "Company: Job title".
    if ":" in title_raw:
        company, title = title_raw.split(":", 1)
        company, title = company.strip(), title.strip()
    else:
        company, title = "Company not specified", title_raw.strip()
    if not title:
        return None

    category = child_text("category")
    eligibility = "Remote listing; candidate-country eligibility not specified"
    return Job(
        id=_job_id("wwr", guid, url), title=title, company=company,
        location="Remote — eligibility not specified",
        remote=_is_remote(f"{title_raw} {category} {description[:500]}"),
        eligibility_text=eligibility, experience_required="",
        salary=None, posted_date=_rss_date(child_text("pubDate")),
        apply_url=url, source="We Work Remotely",
        hiring_model="Not specified", description=description[:12000],
    )


async def _get_json(client: httpx.AsyncClient, url: str, params: dict | None = None) -> Any:
    response = await client.get(url, params=params)
    response.raise_for_status()
    return response.json()


async def fetch_remotive(client: httpx.AsyncClient | None = None,
                         search: str = "AI LLM RAG Python") -> list[Job]:
    """Search Remotive across AI engineering and agentic-AI terms."""
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(timeout=TIMEOUT, headers=HEADERS)
    try:
        queries = tuple(dict.fromkeys((
            search, "Agentic AI", "AI Agents", "Multi-Agent Systems",
            "CrewAI", "LangGraph", "MCP", "AI Automation",
        )))

        async def one_query(query: str) -> list[Job]:
            try:
                payload = await _get_json(
                    client, "https://remotive.com/api/remote-jobs",
                    {"search": query, "limit": 100},
                )
                items = payload.get("jobs", []) if isinstance(payload, dict) else []
                return [
                    job for item in items if isinstance(item, dict)
                    if (job := _normalise_remotive(item)) is not None
                ]
            except (httpx.HTTPError, ValueError, TypeError) as exc:
                log.warning(
                    "source.query_failed source=Remotive query=%s error=%s",
                    query, type(exc).__name__,
                )
                return []

        groups = await asyncio.gather(*(one_query(query) for query in queries))
        unique = {job.id: job for group in groups for job in group}
        jobs = list(unique.values())
        log.info(
            "source.completed source=Remotive queries=%d fetched=%d",
            len(queries), len(jobs),
        )
        return jobs
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        log.warning("source.failed source=Remotive error=%s", type(exc).__name__)
        return []
    finally:
        if owns_client:
            await client.aclose()


async def fetch_remoteok(client: httpx.AsyncClient | None = None) -> list[Job]:
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(timeout=TIMEOUT, headers=HEADERS)
    try:
        payload = await _get_json(client, "https://remoteok.com/api")
        items = payload if isinstance(payload, list) else []
        jobs = [job for item in items if isinstance(item, dict) and item.get("position")
                if (job := _normalise_remoteok(item)) is not None]
        log.info("source.completed source=RemoteOK fetched=%d", len(jobs))
        return jobs
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        log.warning("source.failed source=RemoteOK error=%s", type(exc).__name__)
        return []
    finally:
        if owns_client:
            await client.aclose()


async def fetch_himalayas(client: httpx.AsyncClient | None = None) -> list[Job]:
    """Search Himalayas by several relevant terms; each query returns up to 20."""
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(timeout=TIMEOUT, headers=HEADERS)
    try:
        queries = (
            "AI engineer", "LLM", "RAG", "Generative AI",
            "Agentic AI", "AI agents", "Multi-agent systems",
            "CrewAI", "LangGraph", "MCP", "AI automation",
        )
        async def one_query(query: str) -> list[Job]:
            try:
                payload = await _get_json(
                    client, "https://himalayas.app/jobs/api/search",
                    {"q": query, "sort": "recent", "page": 1},
                )
                items = payload.get("jobs", []) if isinstance(payload, dict) else []
                if not items and isinstance(payload, dict):
                    items = payload.get("data", [])
                return [job for item in items if isinstance(item, dict)
                        if (job := _normalise_himalayas(item)) is not None]
            except (httpx.HTTPError, ValueError, TypeError) as exc:
                log.warning("source.query_failed source=Himalayas query=%s error=%s",
                            query, type(exc).__name__)
                return []

        groups = await asyncio.gather(*(one_query(query) for query in queries))
        unique = {job.id: job for group in groups for job in group}
        jobs = list(unique.values())
        log.info("source.completed source=Himalayas fetched=%d", len(jobs))
        return jobs
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        log.warning("source.failed source=Himalayas error=%s", type(exc).__name__)
        return []
    finally:
        if owns_client:
            await client.aclose()


async def fetch_jobicy(client: httpx.AsyncClient | None = None) -> list[Job]:
    """Search Jobicy across AI engineering and agentic-AI tags."""
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(timeout=TIMEOUT, headers=HEADERS)
    try:
        queries = (
            "AI", "LLM", "RAG", "Agentic AI", "AI Agents",
            "Multi-Agent", "CrewAI", "LangGraph", "MCP",
        )

        async def one_query(tag: str) -> list[Job]:
            try:
                payload = await _get_json(
                    client, "https://jobicy.com/api/jobs",
                    {"count": 100, "tag": tag, "order": "newest"},
                )
                items = payload.get("jobs", []) if isinstance(payload, dict) else []
                return [
                    job for item in items if isinstance(item, dict)
                    if (job := _normalise_jobicy(item)) is not None
                ]
            except (httpx.HTTPError, ValueError, TypeError) as exc:
                log.warning(
                    "source.query_failed source=Jobicy tag=%s error=%s",
                    tag, type(exc).__name__,
                )
                return []

        groups = await asyncio.gather(*(one_query(tag) for tag in queries))
        unique = {job.id: job for group in groups for job in group}
        jobs = list(unique.values())
        log.info(
            "source.completed source=Jobicy queries=%d fetched=%d",
            len(queries), len(jobs),
        )
        return jobs
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        log.warning("source.failed source=Jobicy error=%s", type(exc).__name__)
        return []
    finally:
        if owns_client:
            await client.aclose()


async def fetch_arbeitnow(client: httpx.AsyncClient | None = None) -> list[Job]:
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(timeout=TIMEOUT, headers=HEADERS)
    try:
        payload = await _get_json(client, "https://www.arbeitnow.com/api/job-board-api")
        items = payload.get("data", []) if isinstance(payload, dict) else []
        jobs = [job for item in items if isinstance(item, dict)
                if (job := _normalise_arbeitnow(item)) is not None]
        log.info("source.completed source=Arbeitnow fetched=%d", len(jobs))
        return jobs
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        log.warning("source.failed source=Arbeitnow error=%s", type(exc).__name__)
        return []
    finally:
        if owns_client:
            await client.aclose()


async def fetch_weworkremotely(client: httpx.AsyncClient | None = None) -> list[Job]:
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(timeout=TIMEOUT, headers=HEADERS)
    try:
        response = await client.get("https://weworkremotely.com/remote-jobs.rss")
        response.raise_for_status()
        root = ET.fromstring(response.text)
        items = root.findall(".//item")
        jobs = [job for item in items
                if (job := _normalise_wwr_item(item)) is not None]
        log.info("source.completed source=WeWorkRemotely fetched=%d", len(jobs))
        return jobs
    except (httpx.HTTPError, ET.ParseError, ValueError, TypeError) as exc:
        log.warning("source.failed source=WeWorkRemotely error=%s", type(exc).__name__)
        return []
    finally:
        if owns_client:
            await client.aclose()


async def fetch_live_jobs() -> list[Job]:
    """Fetch all six public sources concurrently; source failures are isolated."""
    fetchers = (
        fetch_remotive,
        fetch_remoteok,
        fetch_himalayas,
        fetch_jobicy,
        fetch_arbeitnow,
        fetch_weworkremotely,
    )
    results = await asyncio.gather(*(fetcher() for fetcher in fetchers), return_exceptions=True)
    all_jobs: list[Job] = []
    for fetcher, result in zip(fetchers, results):
        if isinstance(result, Exception):
            log.warning("source.failed source=%s error=%s",
                        fetcher.__name__, type(result).__name__)
            continue
        all_jobs.extend(result)

    # Remove exact cross-source duplicates by canonical application URL.
    unique: dict[str, Job] = {}
    for job in all_jobs:
        key = str(job.apply_url).rstrip("/").lower()
        if key not in unique:
            unique[key] = job
    log.info("sources.completed sources=%d total=%d unique=%d", len(fetchers), len(all_jobs), len(unique))
    return list(unique.values())
