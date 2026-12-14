from app.schemas import DemoResponse


class LessonRepository:
    def __init__(self, lab_id: str, title: str) -> None:
        self.lab_id = lab_id
        self.title = title

    def get_demo(self) -> DemoResponse:
        return DemoResponse(id=self.lab_id, title=self.title, ready=True)
