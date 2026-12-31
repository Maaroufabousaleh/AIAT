"""Narrow authenticated HTTP surface for the AIAT sandbox executor."""

from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

import anyio
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from .auth import verify_signed_request
from .config import SandboxExecutorSettings, get_settings
from .runner import EvidenceIntegrityError, JobConflictError, SandboxRunner
from .schemas import SandboxJobRequest

logger = logging.getLogger("aiat.sandbox_executor")


def create_app(settings: SandboxExecutorSettings | None = None) -> FastAPI:
    resolved = settings or get_settings()
    runner = SandboxRunner(resolved)
    semaphore = anyio.Semaphore(resolved.max_concurrency)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        logger.info(
            "sandbox_executor_started",
            extra={
                "profile": resolved.profile,
                "runtime": resolved.runtime,
                "image_pinned": True,
                "max_concurrency": resolved.max_concurrency,
            },
        )
        yield

    app = FastAPI(
        title="AIAT Restricted Sandbox Executor",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.sandbox_runner = runner
    app.state.sandbox_settings = resolved

    @app.get("/health")
    async def health() -> JSONResponse:
        ready, reason = await anyio.to_thread.run_sync(runner.runtime_ready)
        body = {
            "status": "READY" if ready else "BLOCKED",
            "service": "sandbox-executor",
            "profile": resolved.profile,
            "runtime": resolved.runtime,
            "image_pinned": True,
            "reason": reason or None,
        }
        return JSONResponse(status_code=200 if ready else 503, content=body)

    @app.post("/v1/jobs/execute")
    async def execute_job(request: Request) -> dict[str, Any]:
        client_id = await verify_signed_request(request, resolved.public_keys)
        try:
            payload = json.loads(await request.body())
        except (TypeError, json.JSONDecodeError) as exc:
            raise HTTPException(400, "Sandbox job body must be valid JSON") from exc
        try:
            job = SandboxJobRequest.model_validate(payload)
        except ValidationError as exc:
            raise HTTPException(
                422,
                {
                    "code": "SANDBOX_JOB_INVALID",
                    "message": "Sandbox job failed schema validation",
                    "errors": exc.errors(include_url=False, include_context=False),
                },
            ) from exc
        try:
            async with semaphore:
                return await runner.execute_job(job, client_id=client_id)
        except JobConflictError as exc:
            raise HTTPException(
                409,
                {"code": "SANDBOX_JOB_CONFLICT", "message": str(exc)},
            ) from exc
        except EvidenceIntegrityError as exc:
            raise HTTPException(
                503,
                {"code": "SANDBOX_EVIDENCE_INTEGRITY_FAILED", "message": str(exc)},
            ) from exc
        except Exception as exc:  # noqa: BLE001 - fail closed without leaking internals
            logger.exception("sandbox_executor_job_failed")
            raise HTTPException(
                503,
                {
                    "code": "SANDBOX_UNAVAILABLE",
                    "message": "Sandbox executor could not complete the job",
                    "reason": type(exc).__name__,
                },
            ) from exc

    @app.get("/v1/jobs/{job_id}/evidence")
    async def get_job_evidence(job_id: UUID, request: Request) -> dict[str, Any]:
        await verify_signed_request(request, resolved.public_keys)
        try:
            evidence = await runner.get_evidence(job_id)
        except EvidenceIntegrityError as exc:
            raise HTTPException(
                503,
                {"code": "SANDBOX_EVIDENCE_INTEGRITY_FAILED", "message": str(exc)},
            ) from exc
        if evidence is None:
            raise HTTPException(404, "Sandbox job evidence not found")
        return evidence

    return app

