"""Async job manager with SSE progress broadcasting and safe Windows subprocess cancellation."""

from __future__ import annotations

import asyncio
import os
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Awaitable, Callable

from app.models.schemas import JobSnapshot, JobStatus


class JobCancelledError(Exception):
    """Raised inside a job coroutine when cancellation is requested."""


@dataclass
class JobContext:
    job_id: str
    manager: "JobManager"
    _cancel_event: asyncio.Event = field(default_factory=asyncio.Event)
    _processes: list[subprocess.Popen[Any] | asyncio.subprocess.Process] = field(default_factory=list)

    @property
    def is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def check_cancelled(self) -> None:
        if self._cancel_event.is_set():
            raise JobCancelledError("Job cancelled by user")

    def register_process(self, proc: subprocess.Popen[Any] | asyncio.subprocess.Process) -> None:
        self._processes.append(proc)

    def unregister_process(self, proc: subprocess.Popen[Any] | asyncio.subprocess.Process) -> None:
        if proc in self._processes:
            self._processes.remove(proc)

    def kill_processes(self) -> None:
        for proc in list(self._processes):
            pid = getattr(proc, "pid", None)
            try:
                if os.name == "nt" and pid:
                    subprocess.run(
                        ["taskkill", "/F", "/T", "/PID", str(pid)],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        check=False,
                    )
                else:
                    proc.kill()
            except Exception:
                pass
        self._processes.clear()

    def update(
        self,
        *,
        stage: str | None = None,
        progress: float | None = None,
        fps: float | None = None,
        eta_sec: float | None = None,
        message: str | None = None,
    ) -> None:
        self.manager._update_job(
            self.job_id,
            stage=stage,
            progress=progress,
            fps=fps,
            eta_sec=eta_sec,
            message=message,
        )


class JobManager:
    """In-memory job coordinator with per-job SSE subscribers."""

    def __init__(self) -> None:
        self._jobs: dict[str, JobSnapshot] = {}
        self._contexts: dict[str, JobContext] = {}
        self._tasks: dict[str, asyncio.Task[Any]] = {}
        self._subscribers: dict[str, list[asyncio.Queue[JobSnapshot]]] = {}

    def get(self, job_id: str) -> JobSnapshot | None:
        return self._jobs.get(job_id)

    def list_jobs(self) -> list[JobSnapshot]:
        return sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)

    def submit(
        self,
        kind: str,
        coro_fn: Callable[[JobContext], Awaitable[dict[str, Any]]],
    ) -> JobSnapshot:
        job_id = uuid.uuid4().hex[:12]
        now = time.time()
        snapshot = JobSnapshot(
            job_id=job_id,
            kind=kind,
            status="queued",
            stage="Queued",
            progress=0.0,
            created_at=now,
            updated_at=now,
        )
        ctx = JobContext(job_id=job_id, manager=self)
        self._jobs[job_id] = snapshot
        self._contexts[job_id] = ctx
        self._subscribers.setdefault(job_id, [])

        async def _runner() -> None:
            self._update_job(job_id, status="running", stage="Starting", progress=0.0)
            try:
                result = await coro_fn(ctx)
                if ctx.is_cancelled:
                    self._update_job(job_id, status="cancelled", stage="Cancelled", message="Cancelled")
                else:
                    self._update_job(
                        job_id,
                        status="completed",
                        stage="Completed",
                        progress=100.0,
                        result=result,
                        message="Done",
                    )
            except (JobCancelledError, asyncio.CancelledError):
                ctx.kill_processes()
                self._update_job(job_id, status="cancelled", stage="Cancelled", message="Cancelled by user")
            except Exception as exc:
                ctx.kill_processes()
                self._update_job(
                    job_id,
                    status="failed",
                    stage="Failed",
                    error=str(exc),
                    message=str(exc),
                )
            finally:
                ctx.kill_processes()

        self._tasks[job_id] = asyncio.create_task(_runner())
        return snapshot

    def cancel(self, job_id: str) -> bool:
        ctx = self._contexts.get(job_id)
        task = self._tasks.get(job_id)
        if not ctx:
            return False
        ctx._cancel_event.set()
        ctx.kill_processes()
        if task and not task.done():
            task.cancel()
        self._update_job(job_id, status="cancelled", stage="Cancelled", message="Cancelling...")
        return True

    def cancel_all(self) -> None:
        for job_id in list(self._contexts.keys()):
            snap = self._jobs.get(job_id)
            if snap and snap.status in ("queued", "running"):
                self.cancel(job_id)

    def _update_job(
        self,
        job_id: str,
        *,
        status: JobStatus | None = None,
        stage: str | None = None,
        progress: float | None = None,
        fps: float | None = None,
        eta_sec: float | None = None,
        message: str | None = None,
        result: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> None:
        snap = self._jobs.get(job_id)
        if not snap:
            return
        updates: dict[str, Any] = {"updated_at": time.time()}
        if status is not None:
            updates["status"] = status
        if stage is not None:
            updates["stage"] = stage
        if progress is not None:
            updates["progress"] = max(0.0, min(100.0, float(progress)))
        if fps is not None:
            updates["fps"] = fps
        if eta_sec is not None:
            updates["eta_sec"] = eta_sec
        if message is not None:
            updates["message"] = message
        if result is not None:
            updates["result"] = result
        if error is not None:
            updates["error"] = error

        new_snap = snap.model_copy(update=updates)
        self._jobs[job_id] = new_snap
        for q in list(self._subscribers.get(job_id, [])):
            try:
                q.put_nowait(new_snap)
            except asyncio.QueueFull:
                pass

    async def subscribe(self, job_id: str) -> AsyncIterator[JobSnapshot]:
        q: asyncio.Queue[JobSnapshot] = asyncio.Queue(maxsize=100)
        self._subscribers.setdefault(job_id, []).append(q)
        try:
            current = self._jobs.get(job_id)
            if current:
                yield current
                if current.status in ("completed", "failed", "cancelled"):
                    return
            while True:
                snap = await q.get()
                yield snap
                if snap.status in ("completed", "failed", "cancelled"):
                    return
        finally:
            subs = self._subscribers.get(job_id, [])
            if q in subs:
                subs.remove(q)


job_manager = JobManager()
