from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


Strategy = Literal[
    "none",
    "single-writer",
    "stale-while-revalidate",
    "ttl-jitter",
    "proactive-refresh",
    "rate-limit",
]


class SimulationRequest(BaseModel):
    model_config = ConfigDict(strict=True)

    scenario_id: str
    strategy: Strategy
    concurrency: int = Field(default=40, ge=1, le=100)
    ttl_ms: int = Field(default=1_000, ge=100, le=10_000)
    backend_latency_ms: int = Field(
        default=400,
        ge=10,
        le=5_000,
    )
    hot_keys: int = Field(default=1, ge=1, le=5)
    stale_allowed: bool = True
    lock_failure: bool = False


class TimelineEvent(BaseModel):
    model_config = ConfigDict(strict=True)

    time_ms: int
    request_id: int
    event: Literal[
        "request",
        "cache-hit",
        "cache-miss",
        "backend-start",
        "backend-complete",
        "cache-set",
        "stale-return",
        "lock-wait",
        "lock-failed",
        "rate-limited",
    ]
    key: str


class CacheObservation(BaseModel):
    model_config = ConfigDict(strict=True)

    events: list[TimelineEvent]
    cache_hits: int
    cache_misses: int
    stale_responses: int
    backend_calls: int
    peak_backend_concurrency: int
    p50_latency_ms: int
    p95_latency_ms: int
    stampedes: int
    explanation: str
