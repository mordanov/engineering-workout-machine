from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from app.cache_contracts import CacheObservation, SimulationRequest
from app.repository import LessonRepository
from app.scenarios import UnknownScenario, get_scenario, get_scenarios
from app.schemas import DemoResponse, HealthResponse
from app.simulator import simulate

LAB_ID = "cache"
LAB_TITLE = "Cache Lab"
app = FastAPI(title=LAB_TITLE)
lessons = LessonRepository(LAB_ID, LAB_TITLE)


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", lab=LAB_ID)


@app.get("/api/demo", response_model=DemoResponse)
def demo() -> DemoResponse:
    return lessons.get_demo()


@app.get("/api/scenarios")
def cache_scenarios():
    return get_scenarios()


@app.post(
    "/api/scenarios/{scenario_id}/run",
    response_model=CacheObservation,
)
def run_cache_scenario(
    scenario_id: str,
    request: SimulationRequest,
) -> CacheObservation:
    if scenario_id != request.scenario_id:
        raise HTTPException(status_code=422, detail="Scenario IDs do not match")
    try:
        get_scenario(scenario_id)
    except UnknownScenario as cause:
        raise HTTPException(status_code=404, detail=str(cause)) from cause
    return simulate(request)


static = Path(__file__).parents[1] / "static"
if static.exists():
    app.mount("/", StaticFiles(directory=static, html=True), name="static")
