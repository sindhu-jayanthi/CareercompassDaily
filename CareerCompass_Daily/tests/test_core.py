from datetime import date
from jobfinder.models import Job
from jobfinder.filters import has_explicit_country_restriction, filter_jobs
from jobfinder.config import load_profile, load_region
from jobfinder.matching import score_job

def job(**kw):
    data = dict(id="x", title="Junior AI Automation Engineer", company="Example",
        location="Remote", remote=True, eligibility_text="Candidate location eligibility not specified",
        experience_required="1-3 years", posted_date=date.today(),
        apply_url="https://example.com/job", source="test",
        description="Python FastAPI PostgreSQL RAG LangChain")
    data.update(kw)
    return Job(**data)

def test_himalayas_ca_us_badge_rejected():
    item = job(location="Canada, United States",
               eligibility_text="Candidate location restrictions: Canada, United States")
    assert has_explicit_country_restriction(item)
    kept, stats = filter_jobs([item], load_profile(), load_region("india"), set())
    assert not kept
    assert stats["explicit_country_restriction"] == 1

def test_fastapi_and_postgres_are_recognised_as_profile_skills():
    result = score_job(job(), load_profile())
    assert "FastAPI" in result.matched_skills
    assert "PostgreSQL" in result.matched_skills
    assert "RAG" in result.matched_skills

def test_region_cli_configs_exist():
    from jobfinder.config import load_regions
    assert set(load_regions()) == {"india", "gulf", "asia_pacific", "europe_uk"}

def test_remote_non_senior_job_passes_basic_filters():
    kept, stats = filter_jobs([job()], load_profile(), load_region("india"), set())
    assert len(kept) == 1
