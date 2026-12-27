from __future__ import annotations

import asyncio
import json
import mimetypes
from collections.abc import Sequence

import aiohttp

from .models import JobInfo


class ServiceError(Exception):
    def __init__(self, status: int | None, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class TranslationClient:
    def __init__(self, base_url: str, token: str, *, timeout: float = 30.0):
        self.base_url = base_url.rstrip("/")
        self._token = token
        self._timeout = timeout
        self._session: aiohttp.ClientSession | None = None

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token}"}

    def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=self._timeout))
        return self._session

    async def close(self) -> None:
        if self._session is not None and not self._session.closed:
            await self._session.close()

    async def _read_text(self, response: aiohttp.ClientResponse) -> str:
        try:
            return await response.text()
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            raise ServiceError(None, "network_error", "无法连接翻译服务") from exc

    async def _read_json(self, response: aiohttp.ClientResponse) -> object:
        text = await self._read_text(response)
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise ServiceError(None, "invalid_response", "服务响应格式无效") from exc

    async def _raise_for_response(self, response: aiohttp.ClientResponse) -> None:
        if 200 <= response.status < 300:
            return
        text = await self._read_text(response)
        code = "http_error"
        message = text or f"HTTP {response.status}"
        try:
            body = json.loads(text)
        except json.JSONDecodeError:
            body = None
        if isinstance(body, dict):
            error = body.get("error")
            if isinstance(error, dict):
                code = str(error.get("code") or code)
                message = str(error.get("message") or message)
        raise ServiceError(response.status, code, message)

    async def _request(self, method: str, url: str, **kwargs: object) -> aiohttp.ClientResponse:
        session = self._get_session()
        try:
            response = await session.request(method, url, **kwargs)
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            raise ServiceError(None, "network_error", "无法连接翻译服务") from exc
        if not 200 <= response.status < 300:
            try:
                await self._raise_for_response(response)
            finally:
                response.release()
        return response

    async def submit_job(
        self,
        images: Sequence[tuple[str, bytes]],
        target_language: str,
        *,
        output: str = "both",
        include_glossary: bool = False,
    ) -> str:
        form = aiohttp.FormData()
        for filename, data in images:
            content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
            form.add_field("images", data, filename=filename, content_type=content_type)
        form.add_field("target_language", target_language)
        form.add_field("output", output)
        form.add_field("include_glossary", "true" if include_glossary else "false")
        response = await self._request(
            "POST",
            f"{self.base_url}/v1/jobs",
            data=form,
            headers=self._headers(),
        )
        try:
            payload = await self._read_json(response)
        finally:
            response.release()
        if not isinstance(payload, dict) or not isinstance(payload.get("job_id"), str):
            raise ServiceError(None, "invalid_response", "服务响应缺少 job_id")
        return payload["job_id"]

    async def get_job(self, job_id: str) -> JobInfo:
        response = await self._request(
            "GET",
            f"{self.base_url}/v1/jobs/{job_id}",
            headers=self._headers(),
        )
        try:
            payload = await self._read_json(response)
        finally:
            response.release()
        if not isinstance(payload, dict):
            raise ServiceError(None, "invalid_response", "服务响应格式无效")
        return JobInfo.from_api(payload)

    async def cancel_job(self, job_id: str) -> str:
        response = await self._request(
            "POST",
            f"{self.base_url}/v1/jobs/{job_id}/cancel",
            headers=self._headers(),
        )
        try:
            payload = await self._read_json(response)
        finally:
            response.release()
        if not isinstance(payload, dict):
            raise ServiceError(None, "invalid_response", "服务响应格式无效")
        return str(payload.get("status") or "")

    async def download_file(self, url: str) -> bytes:
        if url.startswith(("http://", "https://")):
            target = url
        elif url.startswith("/"):
            target = f"{self.base_url}{url}"
        else:
            target = f"{self.base_url}/{url}"
        response = await self._request("GET", target, headers=self._headers())
        try:
            try:
                return await response.read()
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                raise ServiceError(None, "network_error", "无法连接翻译服务") from exc
        finally:
            response.release()
