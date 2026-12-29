import logging

from jobfinder.config import load_profile, load_region
from jobfinder.filters import filter_jobs
from jobfinder.matching import score_job
from jobfinder.critic import critic_review
from jobfinder.verification import mock_verify_url
from jobfinder.emailer import render_digest
from jobfinder.state import load_sent_ids
from jobfinder.llm_analyzer import analyze_jobs_batch

log = logging.getLogger("jobfinder.pipeline")


def _build_digest(jobs, profile, region, source_label):
    sent_ids = load_sent_ids()
    filtered, stats = filter_jobs(jobs, profile, region, sent_ids)
    log.info("filter.completed region=%s stats=%s", region["key"], stats)

    baseline_matches = []
    llm_candidates = []

    for job in filtered:
        result = critic_review(job, score_job(job, profile))
        if result.score < 65:
            log.info("matching.rejected job_id=%s score=%d", job.id, result.score)
            continue

        # Syntax-only check; this does not confirm that the vacancy is open.
        if not mock_verify_url(str(job.apply_url)):
            log.info("url_format.rejected job_id=%s", job.id)
            continue

        item = {
            "job": job,
            "score": result.score,
            "baseline_score": result.score,
            "reasons": result.reasons,
            "matched_skills": result.matched_skills,
            "missing_skills": result.missing_skills,
            "eligibility": result.eligibility,
            "resume_tip": result.resume_tip,
            "critic_note": result.critic_note,
            "llm_analysis": None,
        }
        baseline_matches.append(item)
        llm_candidates.append(job)

    # One batch request for at most 10 already-filtered, baseline-qualified jobs.
    # No API key or an API failure means the existing deterministic flow is used.
    llm_results = analyze_jobs_batch(llm_candidates[:10], profile)

    for item in baseline_matches:
        analysis = llm_results.get(str(item["job"].id))
        if not analysis:
            continue

        item["llm_analysis"] = analysis
        # Blend deterministic and LLM scores. The LLM cannot bypass hard filters
        # or the existing minimum baseline score.
        blended = round(item["baseline_score"] * 0.55 + analysis["fit_score"] * 0.45)
        item["score"] = max(65, min(100, blended))
        item["resume_tip"] = analysis.get("resume_tip") or item["resume_tip"]
        item["reasons"] = list(dict.fromkeys(
            (item["reasons"] or []) + (analysis.get("strengths") or [])
        ))

    baseline_matches.sort(key=lambda item: item["score"], reverse=True)
    matches = baseline_matches[:10]

    final_stats = {
        **stats,
        "scored": len(filtered),
        "url_format_passed": len(baseline_matches),
        "llm_analysed": len(llm_results),
        "sent": 0,
    }
    subject, html = render_digest(region["display_name"], matches, final_stats)
    log.info(
        "email.dry_run_ready region=%s source=%s subject=%r jobs=%d llm_analysed=%d actual_send=false",
        region["key"], source_label, subject, len(matches), len(llm_results)
    )
    return subject, html, final_stats


def run_india_dry_run() -> tuple[str, str, dict]:
    """Offline fixture preview remains available for the India region."""
    from jobfinder.sources.mock_source import fetch_mock_india_jobs

    profile = load_profile()
    region = load_region("india")
    log.info("supervisor.plan region=india sources=mock_fixture budget=offline")
    jobs = fetch_mock_india_jobs()
    log.info("search_agent.completed candidates=%d source=mock_fixture", len(jobs))
    return _build_digest(jobs, profile, region, "mock_fixture")


async def run_region_live(region_key: str):
    """Fetch public feeds, apply region policy and render a preview."""
    from jobfinder.sources.live_sources import fetch_live_jobs

    profile = load_profile()
    region = load_region(region_key)
    log.info(
        "supervisor.plan region=%s sources=live_feeds mode=live_fetch",
        region_key,
    )
    jobs = await fetch_live_jobs()
    log.info("search_agent.completed region=%s candidates=%d", region_key, len(jobs))
    return _build_digest(jobs, profile, region, "live_sources")


async def run_india_with_jobs():
    """Backward-compatible wrapper for the previous India command."""
    return await run_region_live("india")
