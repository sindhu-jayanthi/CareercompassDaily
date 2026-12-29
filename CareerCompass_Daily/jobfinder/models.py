from datetime import date
from typing import Literal
from pydantic import BaseModel, Field, HttpUrl, ConfigDict

class Job(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    title: str
    company: str
    location: str = "Not specified"
    remote: bool
    eligibility_text: str = ""
    experience_required: str = ""
    salary: str | None = None
    posted_date: date
    apply_url: HttpUrl
    source: str
    hiring_model: str = "Not specified"
    description: str = ""

class MatchResult(BaseModel):
    score: int = Field(ge=0, le=100)
    reasons: list[str]
    matched_skills: list[str]
    missing_skills: list[str]
    eligibility: Literal["confirmed", "unclear"]
    resume_tip: str
    critic_note: str = ""
