import asyncio
from collections import defaultdict

from linguagacha.client import ServiceError
from linguagacha.models import JobInfo, ResultFile
from linguagacha.tracker import JobTracker


def _job(job_id="a" * 32, status="running", *, files=(), error=None):
    return JobInfo(
        job_id=job_id,
        status=status,
        phase=None,
        progress=None,
        created_at=None,
        started_at=None,
        finished_at=None,
        error=error,
        files=tuple(files),
    )


def _file(job_id, fid, kind):
    return ResultFile(
        id=fid,
        kind=kind,
        filename=f"{fid}.jpg",
        content_type="image/jpeg",
        size_bytes=3,
        url=f"/v1/jobs/{job_id}/files/{fid}",
    )


class FakeClient:
    def __init__(self, responses, downloads=None):
        self.responses = {key: list(value) for key, value in responses.items()}
        self.downloads = {key: list(value) for key, value in (downloads or {}).items()}
        self.calls = defaultdict(int)
        self.download_calls = defaultdict(int)

    async def get_job(self, job_id):
        self.calls[job_id] += 1
        sequence = self.responses[job_id]
        item = sequence.pop(0) if len(sequence) > 1 else sequence[0]
        if isinstance(item, BaseException):
            raise item
        return item

    async def download_file(self, url):
        self.download_calls[url] += 1
        sequence = self.downloads[url]
        item = sequence.pop(0) if len(sequence) > 1 else sequence[0]
        if isinstance(item, BaseException):
            raise item
        return item


async def _wait_until(predicate, timeout=2.0):
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while not predicate():
        if loop.time() > deadline:
            raise AssertionError("timed out waiting for tracker state")
        await asyncio.sleep(0.005)


class Recorder:
    def __init__(self):
        self.delivered = []
        self.notices = []

    async def deliver(self, umo, files):
        self.delivered.append((umo, list(files)))

    async def notify(self, umo, text):
        self.notices.append((umo, text))


def _make_tracker(client, recorder, *, interval=0.01, timeout=2.0, deliver=None):
    return JobTracker(
        client,
        poll_interval_seconds=interval,
        poll_timeout_seconds=timeout,
        deliver_images=deliver or recorder.deliver,
        notify_text=recorder.notify,
    )


async def test_success_delivers_translated_files_in_order_and_removes_task():
    job_id = "a" * 32
    client = FakeClient(
        {
            job_id: [
                _job(job_id, "running"),
                _job(
                    job_id,
                    "succeeded",
                    files=(
                        _file(job_id, "file-003", "bilingual"),
                        _file(job_id, "file-001", "translated"),
                        _file(job_id, "file-002", "translated"),
                    ),
                ),
            ]
        },
        downloads={
            f"/v1/jobs/{job_id}/files/file-001": [b"one"],
            f"/v1/jobs/{job_id}/files/file-002": [b"two"],
            f"/v1/jobs/{job_id}/files/file-003": [b"bilingual"],
        },
    )
    recorder = Recorder()
    tracker = _make_tracker(client, recorder)
    tracker.track(job_id, "session-1", "JA")
    assert tracker.is_tracking(job_id)
    await _wait_until(lambda: not tracker.is_tracking(job_id))

    assert len(recorder.delivered) == 1
    umo, files = recorder.delivered[0]
    assert umo == "session-1"
    assert [(f.filename, f.content_type, f.data) for f in files] == [
        ("file-001.jpg", "image/jpeg", b"one"),
        ("file-002.jpg", "image/jpeg", b"two"),
    ]
    assert recorder.notices == []
    assert client.download_calls[f"/v1/jobs/{job_id}/files/file-003"] == 0
    await tracker.stop()


async def test_failed_job_notifies_and_removes_task():
    job_id = "a" * 32
    client = FakeClient(
        {
            job_id: [
                _job(job_id, "failed", error={"code": "job_timeout", "message": "任务超时"}),
            ]
        }
    )
    recorder = Recorder()
    tracker = _make_tracker(client, recorder)
    tracker.track(job_id, "session-1", "ZH")
    await _wait_until(lambda: not tracker.is_tracking(job_id))

    assert len(recorder.notices) == 1
    umo, text = recorder.notices[0]
    assert umo == "session-1"
    assert "job_timeout" in text
    assert recorder.delivered == []
    await tracker.stop()


async def test_external_cancel_notifies_but_requested_cancel_is_silent():
    external_id = "a" * 32
    local_id = "b" * 32
    client = FakeClient(
        {
            external_id: [_job(external_id, "canceled")],
            local_id: [_job(local_id, "canceled")],
        }
    )
    recorder = Recorder()
    tracker = _make_tracker(client, recorder)
    tracker.track(external_id, "session-1", "ZH")
    tracker.track(local_id, "session-1", "ZH")
    tracker.mark_cancel_requested(local_id)
    await _wait_until(lambda: not tracker.is_tracking(external_id) and not tracker.is_tracking(local_id))

    notices = [text for _, text in recorder.notices]
    assert len(notices) == 1
    assert "取消" in notices[0]
    await tracker.stop()


async def test_transient_get_job_error_is_retried_until_success():
    job_id = "a" * 32
    client = FakeClient(
        {
            job_id: [
                ServiceError(None, "network_error", "offline"),
                _job(job_id, "succeeded", files=(_file(job_id, "file-001", "translated"),)),
            ]
        },
        downloads={f"/v1/jobs/{job_id}/files/file-001": [b"data"]},
    )
    recorder = Recorder()
    tracker = _make_tracker(client, recorder)
    tracker.track(job_id, "session-1", "ZH")
    await _wait_until(lambda: not tracker.is_tracking(job_id))

    assert client.calls[job_id] >= 2
    assert len(recorder.delivered) == 1
    assert recorder.notices == []
    await tracker.stop()


async def test_delivery_failure_is_retried_without_duplicate_notice():
    job_id = "a" * 32
    client = FakeClient(
        {
            job_id: [
                _job(job_id, "succeeded", files=(_file(job_id, "file-001", "translated"),)),
            ]
        },
        downloads={
            f"/v1/jobs/{job_id}/files/file-001": [
                ServiceError(None, "network_error", "offline"),
                b"data",
            ]
        },
    )
    recorder = Recorder()
    tracker = _make_tracker(client, recorder)
    tracker.track(job_id, "session-1", "ZH")
    await _wait_until(lambda: not tracker.is_tracking(job_id))

    assert client.download_calls[f"/v1/jobs/{job_id}/files/file-001"] == 2
    assert len(recorder.delivered) == 1
    assert recorder.notices == []
    await tracker.stop()


async def test_delivery_failure_until_timeout_sends_manual_fetch_hint():
    job_id = "a" * 32
    client = FakeClient(
        {
            job_id: [
                _job(job_id, "succeeded", files=(_file(job_id, "file-001", "translated"),)),
            ]
        },
        downloads={f"/v1/jobs/{job_id}/files/file-001": [ServiceError(None, "network_error", "offline")]},
    )
    recorder = Recorder()
    tracker = _make_tracker(client, recorder, interval=0.01, timeout=0.2)
    tracker.track(job_id, "session-1", "ZH")
    await _wait_until(lambda: not tracker.is_tracking(job_id))

    assert len(recorder.notices) == 1
    text = recorder.notices[0][1]
    assert job_id in text
    assert "/译图 单语" in text
    await tracker.stop()


async def test_poll_timeout_notifies_and_removes_task():
    job_id = "a" * 32
    client = FakeClient({job_id: [_job(job_id, "running")]})
    recorder = Recorder()
    tracker = _make_tracker(client, recorder, interval=0.01, timeout=0.2)
    tracker.track(job_id, "session-1", "ZH")
    await _wait_until(lambda: not tracker.is_tracking(job_id))

    assert len(recorder.notices) == 1
    text = recorder.notices[0][1]
    assert job_id in text
    assert "/译图 单语" in text
    await tracker.stop()


async def test_404_and_401_notify_and_stop_polling():
    missing_id = "a" * 32
    unauthorized_id = "b" * 32
    client = FakeClient(
        {
            missing_id: [ServiceError(404, "job_not_found", "missing")],
            unauthorized_id: [ServiceError(401, "unauthorized", "bad")],
        }
    )
    recorder = Recorder()
    tracker = _make_tracker(client, recorder)
    tracker.track(missing_id, "session-1", "ZH")
    tracker.track(unauthorized_id, "session-2", "ZH")
    await _wait_until(lambda: not tracker.is_tracking(missing_id) and not tracker.is_tracking(unauthorized_id))

    notices = dict((umo, text) for umo, text in recorder.notices)
    assert "不存在或已过期" in notices["session-1"]
    assert "令牌" in notices["session-2"]
    assert client.calls[missing_id] == 1
    assert client.calls[unauthorized_id] == 1
    await tracker.stop()


async def test_multiple_tasks_deliver_to_own_sessions_and_stop_cancels_pending():
    job_a = "a" * 32
    job_b = "b" * 32
    pending = "c" * 32
    client = FakeClient(
        {
            job_a: [_job(job_a, "succeeded", files=(_file(job_a, "file-001", "translated"),))],
            job_b: [_job(job_b, "succeeded", files=(_file(job_b, "file-001", "translated"),))],
            pending: [_job(pending, "running")],
        },
        downloads={
            f"/v1/jobs/{job_a}/files/file-001": [b"a"],
            f"/v1/jobs/{job_b}/files/file-001": [b"b"],
        },
    )
    recorder = Recorder()
    tracker = _make_tracker(client, recorder, interval=0.01, timeout=10.0)
    tracker.track(job_a, "session-a", "ZH")
    tracker.track(job_b, "session-b", "JA")
    tracker.track(pending, "session-c", "EN")
    await _wait_until(lambda: not tracker.is_tracking(job_a) and not tracker.is_tracking(job_b))

    sessions = {umo: files[0].data for umo, files in recorder.delivered}
    assert sessions == {"session-a": b"a", "session-b": b"b"}
    assert tracker.is_tracking(pending)

    await tracker.stop()
    assert not tracker.is_tracking(pending)
    calls_after_stop = client.calls[pending]
    await asyncio.sleep(0.05)
    assert client.calls[pending] == calls_after_stop
    assert recorder.notices == []


async def test_track_after_stop_is_noop():
    job_id = "a" * 32
    client = FakeClient({job_id: [_job(job_id, "succeeded")]})
    recorder = Recorder()
    tracker = _make_tracker(client, recorder)
    await tracker.stop()
    tracker.track(job_id, "session-1", "ZH")
    assert not tracker.is_tracking(job_id)
    await asyncio.sleep(0.02)
    assert client.calls[job_id] == 0
