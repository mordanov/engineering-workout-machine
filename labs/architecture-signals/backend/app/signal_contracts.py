from typing import Literal

from pydantic import BaseModel, HttpUrl


class ArchitectureSignal(BaseModel):
    id: str
    issue_title: str | None
    title: str
    url: HttpUrl
    source: str
    published_at: str | None
    fetched_at: str
    topics: list[str]
    categorization_confidence: float


class LearnerClassificationRequest(BaseModel):
    signal_id: str
    classification: Literal["pattern", "tradeoff", "hype"]


class LearnerClassificationResult(BaseModel):
    signal_id: str
    learner_classification: Literal["pattern", "tradeoff", "hype"]
    reference_classification: Literal["pattern", "tradeoff", "hype"]
    explanation: str
