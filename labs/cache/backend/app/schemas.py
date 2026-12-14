from typing import Literal
from pydantic import BaseModel

class HealthResponse(BaseModel):
    status: Literal["ok"]
    lab: str

class DemoResponse(BaseModel):
    id: str
    title: str
    ready: Literal[True]
