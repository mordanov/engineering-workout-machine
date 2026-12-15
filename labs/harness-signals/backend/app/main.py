from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.staticfiles import StaticFiles

from app.refresh import refresh_sources
from app.repository import LessonRepository
from app.schemas import DemoResponse, HealthResponse
from app.signal_contracts import RefreshResult, Signal, SourceStatus
from app.store import SignalStore

LAB_ID = "harness-signals"
LAB_TITLE = "Harness Engineering Signals"
app = FastAPI(title=LAB_TITLE)
lessons = LessonRepository(LAB_ID, LAB_TITLE)
store = SignalStore.from_environment()


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", lab=LAB_ID)


@app.get("/api/demo", response_model=DemoResponse)
def demo() -> DemoResponse:
    return lessons.get_demo()


@app.get("/api/signals", response_model=list[Signal])
def signals(topic: str | None = Query(default=None, max_length=50)) -> list[Signal]:
    return store.list_signals(topic=topic)


@app.get("/api/refresh-status", response_model=list[SourceStatus])
def refresh_status() -> list[SourceStatus]:
    return store.list_source_statuses()


@app.post("/api/refresh", response_model=RefreshResult)
def refresh() -> RefreshResult:
    return refresh_sources(store)


static = Path(__file__).parents[1] / "static"
if static.exists():
    app.mount("/", StaticFiles(directory=static, html=True), name="static")
