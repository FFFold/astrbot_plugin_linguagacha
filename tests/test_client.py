import asyncio
import socket

import pytest
from aiohttp import web

from linguagacha.client import ServiceError, TranslationClient
from linguagacha.models import JobInfo

JOB_ID = "a" * 32


def _job_payload(status="running"):
    return {
        "job_id": JOB_ID,
        "status": status,
        "phase": "翻译中",
        "progress": {"percent": 50.0},
        "created_at": "2026-12-27T00:00:00.000Z",
        "started_at": "2026-12-27T00:00:01.000Z",
        "finished_at": None,
        "error": None,
        "result": (
            {
                "files": [
                    {
                        "id": "file-001",
                        "kind": "translated",
                        "filename": "1.jpg",
                        "content_type": "image/jpeg",
                        "size_bytes": 3,
                        "url": f"/v1/jobs/{JOB_ID}/files/file-001",
                    },
                    {
                        "id": "file-002",
                        "kind": "bilingual",
                        "filename": "1.jpg",
                        "content_type": "image/jpeg",
                        "size_bytes": 4,
                        "url": f"/v1/jobs/{JOB_ID}/files/file-002",
                    },
                ]
            }
            if status == "succeeded"
            else None
        ),
    }


async def _client_for(aiohttp_server, app):
    server = await aiohttp_server(app)
    client = TranslationClient(str(server.make_url("")).rstrip("/"), "secret-token")
    return client


async def test_submit_job_sends_multipart_fields_in_order(aiohttp_server):
    seen = {}

    async def submit(request):
        seen["auth"] = request.headers.get("Authorization")
        parts = []
        reader = await request.multipart()
        while True:
            part = await reader.next()
            if part is None:
                break
            data = await part.read()
            parts.append((part.name, part.filename, part.headers.get("Content-Type"), data))
        seen["parts"] = parts
        return web.json_response({"job_id": JOB_ID, "status": "queued", "poll_url": f"/v1/jobs/{JOB_ID}"}, status=202)

    app = web.Application()
    app.router.add_post("/v1/jobs", submit)
    client = await _client_for(aiohttp_server, app)
    try:
        job_id = await client.submit_job(
            [("1.jpg", b"first"), ("2.png", b"second")],
            "JA",
            output="both",
            include_glossary=False,
        )
    finally:
        await client.close()

    assert job_id == JOB_ID
    assert seen["auth"] == "Bearer secret-token"
    images = [p for p in seen["parts"] if p[0] == "images"]
    assert [(p[1], p[3]) for p in images] == [("1.jpg", b"first"), ("2.png", b"second")]
    assert images[0][2] == "image/jpeg"
    assert images[1][2] == "image/png"
    fields = {p[0]: p[3].decode() for p in seen["parts"] if p[0] != "images"}
    assert fields == {"target_language": "JA", "output": "both", "include_glossary": "false"}


async def test_get_job_parses_status_and_result_files(aiohttp_server):
    async def get_job(request):
        return web.json_response(_job_payload("succeeded"))

    app = web.Application()
    app.router.add_get("/v1/jobs/{job_id}", get_job)
    client = await _client_for(aiohttp_server, app)
    try:
        job = await client.get_job(JOB_ID)
    finally:
        await client.close()

    assert job.job_id == JOB_ID
    assert job.status == "succeeded"
    assert job.phase == "翻译中"
    assert job.progress == {"percent": 50.0}
    assert job.terminal is True
    assert [(f.id, f.kind, f.filename, f.content_type, f.size_bytes) for f in job.files] == [
        ("file-001", "translated", "1.jpg", "image/jpeg", 3),
        ("file-002", "bilingual", "1.jpg", "image/jpeg", 4),
    ]


def test_job_info_tolerates_missing_optional_fields_and_terminal_flag():
    job = JobInfo.from_api({"job_id": JOB_ID, "status": "running"})
    assert job.phase is None
    assert job.progress is None
    assert job.error is None
    assert job.files == ()
    assert job.terminal is False


async def test_cancel_job_returns_status_string(aiohttp_server):
    async def cancel(request):
        return web.json_response({"job_id": JOB_ID, "status": "running"}, status=202)

    app = web.Application()
    app.router.add_post("/v1/jobs/{job_id}/cancel", cancel)
    client = await _client_for(aiohttp_server, app)
    try:
        assert await client.cancel_job(JOB_ID) == "running"
    finally:
        await client.close()


async def test_error_response_maps_to_service_error(aiohttp_server):
    async def get_job(request):
        job_id = request.match_info["job_id"]
        cases = {
            "v400": (400, "validation_failed", "bad input"),
            "u401": (401, "unauthorized", "bad token"),
            "n404": (404, "job_not_found", "missing"),
            "q429": (429, "queue_full", "busy"),
            "s500": (500, "internal_error", "boom"),
        }
        status, code, message = cases[job_id]
        return web.json_response({"error": {"code": code, "message": message}}, status=status)

    app = web.Application()
    app.router.add_get("/v1/jobs/{job_id}", get_job)
    client = await _client_for(aiohttp_server, app)
    try:
        expected = {
            "v400": (400, "validation_failed", "bad input"),
            "u401": (401, "unauthorized", "bad token"),
            "n404": (404, "job_not_found", "missing"),
            "q429": (429, "queue_full", "busy"),
            "s500": (500, "internal_error", "boom"),
        }
        for job_id, (status, code, message) in expected.items():
            with pytest.raises(ServiceError) as exc:
                await client.get_job(job_id)
            assert (exc.value.status, exc.value.code, exc.value.message) == (status, code, message)
    finally:
        await client.close()


async def test_non_json_error_body_becomes_http_error(aiohttp_server):
    async def bad_gateway(request):
        return web.Response(status=502, text="bad gateway")

    app = web.Application()
    app.router.add_get("/v1/jobs/{job_id}", bad_gateway)
    client = await _client_for(aiohttp_server, app)
    try:
        with pytest.raises(ServiceError) as exc:
            await client.get_job(JOB_ID)
    finally:
        await client.close()

    assert exc.value.status == 502
    assert exc.value.code == "http_error"


async def test_cancel_conflict_maps_to_service_error(aiohttp_server):
    async def cancel_conflict(request):
        return web.json_response(
            {"error": {"code": "job_not_cancelable", "message": "done"}},
            status=409,
        )

    app = web.Application()
    app.router.add_post("/v1/jobs/{job_id}/cancel", cancel_conflict)
    client = await _client_for(aiohttp_server, app)
    try:
        with pytest.raises(ServiceError) as exc:
            await client.cancel_job(JOB_ID)
    finally:
        await client.close()

    assert exc.value.status == 409
    assert exc.value.code == "job_not_cancelable"


async def test_download_file_uses_relative_url_and_bearer_header(aiohttp_server):
    async def file_handler(request):
        assert request.headers.get("Authorization") == "Bearer secret-token"
        return web.Response(body=b"\x89PNGdata", content_type="image/png")

    app = web.Application()
    app.router.add_get("/v1/jobs/{job_id}/files/{file_id}", file_handler)
    client = await _client_for(aiohttp_server, app)
    try:
        data = await client.download_file(f"/v1/jobs/{JOB_ID}/files/file-001")
        assert data == b"\x89PNGdata"
        assert await client.download_file(f"{client.base_url}/v1/jobs/{JOB_ID}/files/file-001") == b"\x89PNGdata"
    finally:
        await client.close()


async def test_network_error_maps_to_service_error():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    client = TranslationClient(f"http://127.0.0.1:{port}", "token", timeout=1.0)
    try:
        with pytest.raises(ServiceError) as exc:
            await client.get_job(JOB_ID)
    finally:
        await client.close()

    assert exc.value.status is None
    assert exc.value.code == "network_error"


async def test_invalid_json_response_maps_to_invalid_response(aiohttp_server):
    async def plain_text(request):
        return web.Response(text="not json", content_type="text/plain")

    app = web.Application()
    app.router.add_get("/v1/jobs/{job_id}", plain_text)
    client = await _client_for(aiohttp_server, app)
    try:
        with pytest.raises(ServiceError) as exc:
            await client.get_job(JOB_ID)
    finally:
        await client.close()

    assert exc.value.status is None
    assert exc.value.code == "invalid_response"


async def test_body_read_timeout_maps_to_network_error(aiohttp_server):
    async def slow_body(request):
        response = web.StreamResponse(headers={"Content-Type": "application/json"})
        await response.prepare(request)
        await response.write(b'{"job_id": "')
        try:
            await asyncio.sleep(0.2)
        except asyncio.CancelledError:
            return response
        await response.write(b'"' + JOB_ID.encode() + b'"}')
        await response.write_eof()
        return response

    app = web.Application()
    app.router.add_get("/v1/jobs/{job_id}", slow_body)
    server = await aiohttp_server(app)
    client = TranslationClient(str(server.make_url("")).rstrip("/"), "secret-token", timeout=0.05)
    try:
        with pytest.raises(ServiceError) as exc:
            await client.get_job(JOB_ID)
    finally:
        await client.close()

    assert exc.value.status is None
    assert exc.value.code == "network_error"
