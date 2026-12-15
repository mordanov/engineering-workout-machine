from pydantic import BaseModel, Field


class IndexChoice(BaseModel):
    columns: list[str] = Field(min_length=1, max_length=3)


class ScenarioRunRequest(BaseModel):
    scenario_id: str
    index: IndexChoice | None = None
    rewrite_id: str | None = None
    samples: int = Field(default=5, strict=True, ge=1, le=10)


class IndexObservation(BaseModel):
    plan: list[str]
    explanation: str
    sample_ms: list[float]
    rows_returned: int
