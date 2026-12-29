from jobfinder.models import MatchResult

def critic_review(job, result: MatchResult) -> MatchResult:
    # Deterministic sanity review. Never upgrades a weak match.
    note = result.critic_note
    if not job.remote:
        note = "Listing is not explicitly remote."
    elif result.score < 65:
        note = "Relevance score is below the configured threshold."
    return result.model_copy(update={"critic_note": note})
