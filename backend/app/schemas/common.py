from typing import Literal

from pydantic import BaseModel


class ErrorResponse(BaseModel):
    code: str
    message: str


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    environment: str
    # Short commit SHA of the running build (Render sets RENDER_GIT_COMMIT); "local" otherwise.
    version: str = "local"


class ReadinessResponse(BaseModel):
    status: Literal["ready", "degraded"]
    database: Literal["up", "down"]
    redis: Literal["up", "down"]

