import asyncio
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Literal

from app.schemas import JobResponse

_JOB_TTL_SEC = 1800
_MAX_JOBS = 200


@dataclass
class _JobEntry:
    job_id: str
    status: Literal["queued", "running", "completed", "failed"] = "queued"
    result: Any = None
    error: str | None = None
    created_at: float = field(default_factory=time.monotonic)


class JobManager:
    """Lightweight bounded async job store for `{ jobId }` + `GET /jobs/{id}` polling."""

    def __init__(self) -> None:
        self._jobs: dict[str, _JobEntry] = {}

    def _prune(self) -> None:
        now = time.monotonic()
        expired = [jid for jid, j in self._jobs.items() if now - j.created_at > _JOB_TTL_SEC]
        for jid in expired:
            self._jobs.pop(jid, None)
        while len(self._jobs) > _MAX_JOBS:
            oldest = next(iter(self._jobs))
            self._jobs.pop(oldest, None)

    def submit(self, coro_factory: Callable[[], Awaitable[Any]]) -> JobResponse:
        self._prune()
        job_id = f"job_{uuid.uuid4().hex[:12]}"
        entry = _JobEntry(job_id=job_id, status="queued")
        self._jobs[job_id] = entry

        async def _runner() -> None:
            entry.status = "running"
            try:
                res = await coro_factory()
                entry.result = res.model_dump(mode="json") if hasattr(res, "model_dump") else res
                entry.status = "completed"
            except Exception as exc:
                entry.error = str(exc)
                entry.status = "failed"

        asyncio.create_task(_runner())
        return JobResponse(jobId=job_id, status="queued")

    def get(self, job_id: str) -> JobResponse | None:
        self._prune()
        entry = self._jobs.get(job_id)
        if not entry:
            return None
        return JobResponse(
            jobId=entry.job_id,
            status=entry.status,
            result=entry.result,
            error=entry.error,
        )
