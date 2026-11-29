"""HTTP composition root. Future use cases will be injected here."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from threading import Lock
from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel

from fourgoats_assistant.bootstrap.settings import Environment, Settings
from fourgoats_assistant.bootstrap.telemetry import create_telemetry
from fourgoats_assistant.observability.contracts import Telemetry


class LivenessResponse(BaseModel):
    status: Literal["ok"] = "ok"


def create_app(settings: Settings | None = None) -> FastAPI:
    config = Settings.from_env() if settings is None else settings
    local_docs = config.environment is Environment.LOCAL

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        startup_lock = Lock()
        abandoned = False
        pending: Telemetry | None = None

        def initialize() -> Telemetry:
            nonlocal pending
            observer = create_telemetry(environment=config.environment.value)
            with startup_lock:
                cleanup = abandoned
                if not cleanup:
                    pending = observer
            if cleanup:
                observer.shutdown()
            return observer

        try:
            telemetry = await asyncio.to_thread(initialize)
        except BaseException:
            # Cancellation cannot stop the worker; retain ownership of its late result.
            with startup_lock:
                abandoned = True
                observer = pending
            if observer is not None:
                await asyncio.to_thread(observer.shutdown)
            raise
        application.state.telemetry = telemetry
        try:
            yield
        finally:
            await asyncio.to_thread(telemetry.shutdown)

    app = FastAPI(
        title="4goats Assistant",
        version="0.1.0",
        docs_url="/docs" if local_docs else None,
        redoc_url=None,
        lifespan=lifespan,
        openapi_url="/openapi.json" if local_docs else None,
    )

    @app.get("/health/live", response_model=LivenessResponse, tags=["health"])
    async def liveness() -> LivenessResponse:
        """Process liveness only; does not assert retrieval or provider readiness."""
        return LivenessResponse()

    return app
