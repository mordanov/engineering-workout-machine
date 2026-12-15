from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.repository import LessonRepository
from app.schemas import DemoResponse, HealthResponse

LAB_ID = "architecture-signals"
LAB_TITLE = "AI & Software Architecture Signals"
app = FastAPI(title=LAB_TITLE)
lessons = LessonRepository(LAB_ID, LAB_TITLE)


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", lab=LAB_ID)


@app.get("/api/demo", response_model=DemoResponse)
def demo() -> DemoResponse:
    return lessons.get_demo()


static = Path(__file__).parents[1] / "static"
if static.exists():
    app.mount("/", StaticFiles(directory=static, html=True), name="static")
