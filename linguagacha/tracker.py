from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from .client import ServiceError
from .models import JobInfo
from .receipt import format_job_status, format_service_error

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DownloadedFile:
    filename: str
    content_type: str
    data: bytes


@dataclass
class TrackedJob:
    job_id: str
    umo: str
    language: str
    cancel_requested: bool = False


DeliverImages = Callable[[str, list[DownloadedFile]], Awaitable[None]]
NotifyText = Callable[[str, str], Awaitable[None]]


class JobTracker:
    def __init__(
        self,
        client: Any,
        *,
        poll_interval_seconds: float,
        poll_timeout_seconds: float,
        deliver_images: DeliverImages,
        notify_text: NotifyText,
    ):
        self._client = client
        self._poll_interval = poll_interval_seconds
        self._poll_timeout = poll_timeout_seconds
        self._deliver_images = deliver_images
        self._notify_text = notify_text
        self._jobs: dict[str, TrackedJob] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._stopped = False

    def track(self, job_id: str, umo: str, language: str) -> None:
        if self._stopped or job_id in self._jobs:
            return
        tracked = TrackedJob(job_id=job_id, umo=umo, language=language)
        self._jobs[job_id] = tracked
        task = asyncio.create_task(self._run(tracked))
        self._tasks[job_id] = task

    def mark_cancel_requested(self, job_id: str) -> None:
        tracked = self._jobs.get(job_id)
        if tracked is not None:
            tracked.cancel_requested = True

    def is_tracking(self, job_id: str) -> bool:
        return job_id in self._jobs

    async def stop(self) -> None:
        self._stopped = True
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._jobs.clear()
        self._tasks.clear()

    async def _run(self, tracked: TrackedJob) -> None:
        deadline = time.monotonic() + self._poll_timeout
        try:
            while True:
                if time.monotonic() >= deadline:
                    await self._notify_timeout(tracked)
                    return
                try:
                    job = await self._client.get_job(tracked.job_id)
                except ServiceError as exc:
                    if exc.status in (401, 404):
                        await self._notify(tracked.umo, format_service_error(exc))
                        return
                    logger.debug("Transient service error while polling %s: %s", tracked.job_id, exc.code)
                    await self._sleep(deadline)
                    continue
                except Exception:
                    logger.exception("Unexpected error while polling job %s", tracked.job_id)
                    await self._sleep(deadline)
                    continue

                if job.status == "succeeded":
                    if await self._try_deliver(tracked, job):
                        return
                    await self._sleep(deadline)
                    continue
                if job.status == "failed":
                    await self._notify(tracked.umo, f"译图任务失败\n{format_job_status(job)}")
                    return
                if job.status == "canceled":
                    if not tracked.cancel_requested:
                        await self._notify(tracked.umo, f"译图任务已取消\n{format_job_status(job)}")
                    return
                await self._sleep(deadline)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Job tracker failed for %s", tracked.job_id)
        finally:
            self._jobs.pop(tracked.job_id, None)
            self._tasks.pop(tracked.job_id, None)

    async def _try_deliver(self, tracked: TrackedJob, job: JobInfo) -> bool:
        files = [item for item in job.files if item.kind == "translated"]
        if not files:
            return False
        downloaded: list[DownloadedFile] = []
        try:
            for item in files:
                data = await self._client.download_file(item.url)
                downloaded.append(DownloadedFile(item.filename, item.content_type, data))
            await self._deliver_images(tracked.umo, downloaded)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.warning("Failed to deliver result for job %s; will retry", tracked.job_id, exc_info=True)
            return False
        return True

    async def _notify_timeout(self, tracked: TrackedJob) -> None:
        text = (
            f"译图任务等待超时。\n任务ID: {tracked.job_id}\n"
            f"可稍后使用 /译图 单语 {tracked.job_id} 或 /译图 双语 {tracked.job_id} 取图，"
            f"或 /译图 状态 {tracked.job_id} 查看。"
        )
        await self._notify(tracked.umo, text)

    async def _notify(self, umo: str, text: str) -> None:
        try:
            await self._notify_text(umo, text)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Failed to send notification to %s", umo)

    async def _sleep(self, deadline: float) -> None:
        remaining = deadline - time.monotonic()
        if remaining > 0:
            await asyncio.sleep(min(self._poll_interval, remaining))
