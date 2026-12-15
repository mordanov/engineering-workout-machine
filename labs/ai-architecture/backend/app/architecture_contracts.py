from collections.abc import Mapping
from typing import Literal, get_args

from pydantic import BaseModel, Field, field_validator


Concern = Literal[
    "batch_ingestion",
    "stream_ingestion",
    "raw_storage",
    "processing",
    "analytical_serving",
    "feature_serving",
    "model_serving",
    "governance",
    "observability",
]

ScoreKey = Literal["cost", "latency", "reliability", "governance", "complexity"]


class ArchitectureChoice(BaseModel):
    concern: Concern
    option: str


class ArchitectureRunRequest(BaseModel):
    scenario_id: str
    choices: list[ArchitectureChoice] = Field(min_length=1, max_length=9)


class RequirementResult(BaseModel):
    requirement: str
    status: Literal["satisfied", "partial", "violated"]
    explanation: str


class DiagramNode(BaseModel):
    id: str
    label: str
    group: str


class ArchitectureObservation(BaseModel):
    nodes: list[DiagramNode]
    edges: list[tuple[str, str]]
    scores: dict[ScoreKey, int]
    requirements: list[RequirementResult]
    tradeoffs: list[str]

    @field_validator("scores", mode="before")
    @classmethod
    def validate_score_schema(cls, scores):
        if not isinstance(scores, Mapping):
            return scores

        required_keys = set(get_args(ScoreKey))
        if set(scores) != required_keys:
            raise ValueError(
                "scores must contain exactly: cost, latency, reliability, "
                "governance, complexity"
            )

        for key, value in scores.items():
            if type(value) is not int:
                raise ValueError(
                    f"scores[{key!r}] must be a strict integer"
                )

        return scores
