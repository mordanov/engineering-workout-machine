from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl


def parse_timestamp(value: str, field: str = "fetched_at") -> datetime:
    if not isinstance(value, str) or value[10:11] not in ("T", "t", " "):
        raise ValueError(f"{field} must be an ISO timestamp")
    try:
        timestamp = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO timestamp") from exc
    return timestamp if timestamp.tzinfo else timestamp.replace(tzinfo=UTC)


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
    warning_count: int = Field(default=0, ge=0)


class RefreshResult(BaseModel):
    signals: list[Signal]
    sources: list[SourceStatus]
