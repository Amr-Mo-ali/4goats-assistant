"""HTTP composition root. Future use cases will be injected here."""

from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel

from fourgoats_assistant.settings import Environment, Settings


class LivenessResponse(BaseModel):
    status: Literal["ok"] = "ok"


def create_app(settings: Settings | None = None) -> FastAPI:
    config = Settings.from_env() if settings is None else settings
    local_docs = config.environment is Environment.LOCAL
    app = FastAPI(
        title="4goats Assistant",
        version="0.1.0",
        docs_url="/docs" if local_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if local_docs else None,
    )

    @app.get("/health/live", response_model=LivenessResponse, tags=["health"])
    async def liveness() -> LivenessResponse:
        """Process liveness only; does not assert retrieval or provider readiness."""
        return LivenessResponse()

    return app
