from linguagacha.client import ServiceError
from linguagacha.models import JobInfo, ResultFile
from linguagacha.receipt import (
    extract_task_id,
    format_job_status,
    format_receipt,
    format_service_error,
    format_usage,
)

JOB_ID = "a" * 32


def _job(status="running", *, phase=None, progress=None, error=None, files=()):
    return JobInfo(
        job_id=JOB_ID,
        status=status,
        phase=phase,
        progress=progress,
        created_at=None,
        started_at=None,
        finished_at=None,
        error=error,
        files=tuple(files),
    )


def test_format_receipt_contains_task_id_language_and_hints():
    text = format_receipt(JOB_ID, "JA")
    assert f"任务ID: {JOB_ID}" in text
    assert "目标语言: 日语" in text
    assert "/译图 单语" in text
    assert "/译图 双语" in text
    assert "/译图 状态" in text
    assert "/译图 取消" in text
    assert "secret" not in text.lower()
    assert "<data>" not in text


def test_extract_task_id_from_receipt_text_with_half_and_full_width_colon():
    assert extract_task_id(f"已提交\n任务ID: {JOB_ID}\n") == JOB_ID
    assert extract_task_id(f"任务ID：{JOB_ID}") == JOB_ID
    assert extract_task_id("普通消息没有任务") is None
    assert extract_task_id(f"任务ID: {JOB_ID[:12]}") is None
    assert extract_task_id(None) is None


def test_format_job_status_variants():
    queued = format_job_status(_job("queued", phase="等待执行"))
    assert JOB_ID in queued
    assert "排队" in queued or "queued" in queued
    assert "等待执行" in queued

    running = format_job_status(_job("running", progress={"percent": 50.0}))
    assert "50" in running

    failed = format_job_status(
        _job("failed", error={"code": "job_timeout", "message": "超时了"})
    )
    assert "job_timeout" in failed
    assert "超时了" in failed

    canceled = format_job_status(_job("canceled"))
    assert JOB_ID in canceled
    assert "取消" in canceled or "canceled" in canceled

    succeeded = format_job_status(
        _job(
            "succeeded",
            files=(
                ResultFile("file-001", "translated", "1.jpg", "image/jpeg", 1, "/x"),
                ResultFile("file-002", "bilingual", "1.jpg", "image/jpeg", 2, "/y"),
            ),
        )
    )
    assert "/译图 单语" in succeeded
    assert "/译图 双语" in succeeded
    assert "1" in succeeded


def test_format_service_error_messages():
    cases = [
        (ServiceError(401, "unauthorized", "bad"), "令牌"),
        (ServiceError(404, "job_not_found", "missing"), "不存在或已过期"),
        (ServiceError(409, "job_not_cancelable", "done"), "已结束"),
        (ServiceError(413, "image_too_large", "big"), "超"),
        (ServiceError(413, "job_too_large", "big"), "超"),
        (ServiceError(429, "queue_full", "busy"), "队列已满"),
        (ServiceError(None, "network_error", "offline"), "无法连接翻译服务"),
        (ServiceError(400, "validation_failed", "At least one image is required."), "At least one image is required."),
    ]
    for error, expected in cases:
        message = format_service_error(error)
        assert expected in message
        assert "token" not in message.lower()


def test_format_usage_lists_all_commands():
    text = format_usage()
    for command in ("/译图", "/译图 单语", "/译图 译文", "/译图 双语", "/译图 状态", "/译图 取消"):
        assert command in text
