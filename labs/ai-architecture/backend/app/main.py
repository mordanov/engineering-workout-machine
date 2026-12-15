from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from app.architecture_contracts import ArchitectureObservation, ArchitectureRunRequest
from app.repository import LessonRepository
from app.scenarios import UnknownScenario, get_catalog, score_scenario
from app.schemas import DemoResponse, HealthResponse

LAB_ID = "ai-architecture"
LAB_TITLE = "AI Architecture Faculty"
app = FastAPI(title=LAB_TITLE)
lessons = LessonRepository(LAB_ID, LAB_TITLE)


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", lab=LAB_ID)


@app.get("/api/demo", response_model=DemoResponse)
def demo() -> DemoResponse:
    return lessons.get_demo()


@app.get("/api/scenarios")
def architecture_scenarios():
    return get_catalog()


@app.post(
    "/api/scenarios/{scenario_id}/run",
    response_model=ArchitectureObservation,
)
def run_architecture(
    scenario_id: str,
    request: ArchitectureRunRequest,
) -> ArchitectureObservation:
    if scenario_id != request.scenario_id:
        raise HTTPException(status_code=422, detail="Scenario IDs do not match")
    try:
        return score_scenario(scenario_id, request.choices)
    except UnknownScenario as cause:
        raise HTTPException(status_code=404, detail=str(cause)) from cause
    except ValueError as cause:
        raise HTTPException(status_code=422, detail=str(cause)) from cause


static = Path(__file__).parents[1] / "static"
if static.exists():
    app.mount("/", StaticFiles(directory=static, html=True), name="static")
