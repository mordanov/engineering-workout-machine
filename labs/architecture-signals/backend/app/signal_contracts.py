from typing import Literal

from pydantic import BaseModel, Field, HttpUrl


class ArchitectureSignal(BaseModel):
    id: str
    issue_title: str | None
    issue_url: HttpUrl
    title: str
    url: HttpUrl
    source: str
    published_at: str | None
    fetched_at: str
    topics: list[str]
    categorization_confidence: float


class SourceStatus(BaseModel):
    state: Literal["fresh", "stale", "unavailable"]
    fetched_at: str | None
    error: str | None = None
    warning_count: int = Field(default=0, ge=0)


class RefreshResult(BaseModel):
    status: SourceStatus
    signals: list[ArchitectureSignal]


class LearnerClassificationRequest(BaseModel):
    signal_id: str
    classification: Literal["pattern", "tradeoff", "hype"]
    expected_title: str | None = None


class LearnerClassificationResult(BaseModel):
    signal_id: str
    learner_classification: Literal["pattern", "tradeoff", "hype"]
    reference_classification: Literal["pattern", "tradeoff", "hype"]
    explanation: str
