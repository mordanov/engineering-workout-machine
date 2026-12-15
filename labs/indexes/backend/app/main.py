from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from app.index_contracts import IndexObservation, ScenarioRunRequest
from app.index_engine import IndexEngine, InvalidChoice, UnknownScenario
from app.repository import LessonRepository
from app.schemas import DemoResponse, HealthResponse

LAB_ID = "indexes"
LAB_TITLE = "Index Lab"
app = FastAPI(title=LAB_TITLE)
lessons = LessonRepository(LAB_ID, LAB_TITLE)
index_engine = IndexEngine()


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", lab=LAB_ID)


@app.get("/api/demo", response_model=DemoResponse)
def demo() -> DemoResponse:
    return lessons.get_demo()


@app.get("/api/scenarios")
def scenarios():
    return index_engine.catalog()


@app.post("/api/scenarios/{scenario_id}/run", response_model=IndexObservation)
def run_scenario(scenario_id: str, request: ScenarioRunRequest) -> IndexObservation:
    if scenario_id != request.scenario_id:
        raise HTTPException(status_code=422, detail="Scenario IDs do not match")
    try:
        return index_engine.run(
            scenario_id,
            columns=request.index.columns if request.index else None,
            samples=request.samples,
            rewrite_id=request.rewrite_id,
        )
    except UnknownScenario as cause:
        raise HTTPException(status_code=404, detail=str(cause)) from cause
    except InvalidChoice as cause:
        raise HTTPException(status_code=422, detail=str(cause)) from cause


static = Path(__file__).parents[1] / "static"
if static.exists():
    app.mount("/", StaticFiles(directory=static, html=True), name="static")
