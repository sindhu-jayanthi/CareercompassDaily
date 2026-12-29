import logging
from jobfinder.config import load_profile, load_region
from jobfinder.filters import filter_jobs
from jobfinder.matching import score_job
from jobfinder.critic import critic_review
from jobfinder.verification import mock_verify_url
from jobfinder.emailer import render_digest, send_email
from jobfinder.state import load_sent_ids, mark_sent

log = logging.getLogger("jobfinder.pipeline")
MIN_SCORE = 65

def _build_digest(jobs, profile, region, source_label):
    sent_ids = load_sent_ids()
    filtered, stats = filter_jobs(jobs, profile, region, sent_ids)
    log.info("filter.completed region=%s stats=%s", region["key"], stats)
    matches = []
    for job in filtered:
        result = critic_review(job, score_job(job, profile))
        if result.score < MIN_SCORE:
            log.info("matching.rejected job_id=%s score=%d", job.id, result.score)
            continue
        if not mock_verify_url(str(job.apply_url)):
            log.info("url_format.rejected job_id=%s", job.id)
            continue
        matches.append({
            "job": job, "score": result.score, "reasons": result.reasons,
            "matched_skills": result.matched_skills, "missing_skills": result.missing_skills,
            "eligibility": result.eligibility, "resume_tip": result.resume_tip,
            "critic_note": result.critic_note,
        })
    matches.sort(key=lambda item: item["score"], reverse=True)
    matches = matches[:10]
    final_stats = {**stats, "scored": len(filtered),
                   "url_format_passed": len(matches), "sent": 0}
    subject, html = render_digest(region["display_name"], matches, final_stats)
    log.info("email.ready region=%s source=%s jobs=%d", region["key"], source_label, len(matches))
    return subject, html, final_stats, matches

def run_india_dry_run():
    from jobfinder.sources.mock_source import fetch_mock_india_jobs
    profile, region = load_profile(), load_region("india")
    subject, html, stats, _ = _build_digest(fetch_mock_india_jobs(), profile, region, "mock_fixture")
    return subject, html, stats

async def run_region_live(region_key: str, send: bool = False):
    from jobfinder.sources.live_sources import fetch_live_jobs
    profile, region = load_profile(), load_region(region_key)
    jobs = await fetch_live_jobs()
    subject, html, stats, matches = _build_digest(jobs, profile, region, "live_sources")
    if send and matches:
        send_email(subject, html)
        mark_sent([str(item["job"].id) for item in matches])
        stats["sent"] = len(matches)
        log.info("email.sent region=%s jobs=%d", region_key, len(matches))
    elif send:
        log.info("email.skipped region=%s reason=no_matches", region_key)
    return subject, html, stats

async def run_india_with_jobs():
    return await run_region_live("india", send=False)
