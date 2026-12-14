from fastapi import FastAPI

from app.repository import LessonRepository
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
