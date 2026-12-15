from typing import Literal

from pydantic import BaseModel, HttpUrl


class Signal(BaseModel):
    id: str
    title: str
    url: HttpUrl
    source: str
    published_at: str | None
    fetched_at: str
    excerpt: str
    topics: list[str]
    confidence: float


class SourceStatus(BaseModel):
    source: str
    state: Literal["fresh", "stale", "unavailable"]
    fetched_at: str | None
    error: str | None = None


class RefreshResult(BaseModel):
    signals: list[Signal]
    sources: list[SourceStatus]
