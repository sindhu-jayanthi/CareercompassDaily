from datetime import date
from jobfinder.models import Job

def fetch_mock_india_jobs():
    return [
        Job(id="mock-1", title="Junior Generative AI Engineer", company="Example AI",
            location="Remote India", remote=True, eligibility_text="Open to applicants in India",
            experience_required="0-2 years", posted_date=date.today(),
            apply_url="https://example.com/jobs/junior-ai", source="Mock fixture",
            description="Python FastAPI LangChain RAG PostgreSQL prompt engineering"),
    ]
