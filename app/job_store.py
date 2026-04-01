from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass
from typing import Any, Awaitable, Callable


@dataclass
class JobRecord:
    job_id: str
    status: str
    created_at: float
    updated_at: float
    progress: float
    message: str
    result: Any | None
    error: str | None


class JobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, JobRecord] = {}
        self._lock = asyncio.Lock()

    async def create(self, message: str = "queued") -> JobRecord:
        now = time.time()
        job = JobRecord(
            job_id=uuid.uuid4().hex,
            status="queued",
            created_at=now,
            updated_at=now,
            progress=0.0,
            message=message,
            result=None,
            error=None,
        )
        async with self._lock:
            self._jobs[job.job_id] = job
        return job

    async def get(self, job_id: str) -> JobRecord | None:
        async with self._lock:
            return self._jobs.get(job_id)

    async def set_running(self, job_id: str, message: str = "running") -> None:
        await self._update(job_id, status="running", message=message)

    async def set_progress(self, job_id: str, progress: float, message: str | None = None) -> None:
        await self._update(job_id, progress=max(0.0, min(1.0, progress)), message=message)

    async def set_succeeded(self, job_id: str, result: Any) -> None:
        await self._update(job_id, status="succeeded", progress=1.0, result=result, message="done")

    async def set_failed(self, job_id: str, error: str) -> None:
        await self._update(job_id, status="failed", error=error, message="failed")

    async def _update(
        self,
        job_id: str,
        *,
        status: str | None = None,
        progress: float | None = None,
        message: str | None = None,
        result: Any | None = None,
        error: str | None = None,
    ) -> None:
        now = time.time()
        async with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            if status is not None:
                job.status = status
            if progress is not None:
                job.progress = progress
            if message is not None:
                job.message = message
            if result is not None:
                job.result = result
            if error is not None:
                job.error = error
            job.updated_at = now


async def run_job(
    job_store: JobStore,
    job_id: str,
    work: Callable[[Callable[[float, str | None], Awaitable[None]]], Awaitable[Any]],
) -> None:
    async def update(progress: float, message: str | None = None) -> None:
        await job_store.set_progress(job_id, progress, message)

    try:
        await job_store.set_running(job_id)
        result = await work(update)
        await job_store.set_succeeded(job_id, result)
    except Exception as exc:  # pragma: no cover
        await job_store.set_failed(job_id, str(exc))
