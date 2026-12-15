from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles

from app.classification import compare_classification
from app.refresh import refresh_archive
from app.repository import LessonRepository
from app.schemas import DemoResponse, HealthResponse
from app.signal_contracts import (
    ArchitectureSignal,
    LearnerClassificationRequest,
    LearnerClassificationResult,
    RefreshResult,
    SourceStatus,
)
from app.store import SignalStore

LAB_ID = "architecture-signals"
LAB_TITLE = "AI & Software Architecture Signals"
app = FastAPI(title=LAB_TITLE)
lessons = LessonRepository(LAB_ID, LAB_TITLE)
store = SignalStore.from_environment()


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", lab=LAB_ID)


@app.get("/api/demo", response_model=DemoResponse)
def demo() -> DemoResponse:
    return lessons.get_demo()


@app.get("/api/signals")
def architecture_signals(
    topic: str | None = Query(default=None, max_length=50),
) -> list[ArchitectureSignal]:
    """List cached public metadata, optionally matching an exact topic."""
    return store.list_signals(topic=topic)


@app.get("/api/refresh-status")
def architecture_refresh_status() -> SourceStatus:
    return store.get_status("dear-architects")


@app.post("/api/refresh")
def architecture_refresh() -> RefreshResult:
    """Refresh Dear Architects, retaining cached cards for failed or skipped issue previews."""
    return refresh_archive(store)


@app.post("/api/classifications")
def classify(request: LearnerClassificationRequest) -> LearnerClassificationResult:
    """Compare a learner's choice against the current cached title, not the author's judgment."""
    signal = store.get_signal(request.signal_id)
    if signal is None:
        raise HTTPException(status_code=404, detail="Signal not found")
    if request.expected_title is not None and request.expected_title != signal.title:
        raise HTTPException(status_code=409, detail="Signal title changed")
    return compare_classification(signal.id, request.classification, signal.title)


static = Path(__file__).parents[1] / "static"
if static.exists():
    app.mount("/", StaticFiles(directory=static, html=True), name="static")
