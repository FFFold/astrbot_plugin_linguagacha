from __future__ import annotations

import re

from .client import ServiceError
from .language import language_display
from .models import JobInfo

TASK_ID_PATTERN = re.compile(r"任务ID\s*[:：]\s*([0-9a-fA-F]{32})")
_STATUS_LABELS = {
    "queued": "排队中",
    "running": "运行中",
    "succeeded": "已完成",
    "failed": "失败",
    "canceled": "已取消",
}


def format_receipt(job_id: str, language_code: str) -> str:
    return "\n".join(
        [
            "已提交译图任务",
            f"任务ID: {job_id}",
            f"目标语言: {language_display(language_code)}",
            "完成后会自动发送译图；引用本条回执可省略任务ID：",
            "/译图 单语",
            "/译图 双语",
            "/译图 状态",
            "/译图 取消",
            f"也可附带任务ID：/译图 状态 {job_id}",
        ]
    )


def extract_task_id(text: str | None) -> str | None:
    if not text:
        return None
    match = TASK_ID_PATTERN.search(text)
    return match.group(1).lower() if match else None


def format_job_status(job: JobInfo) -> str:
    label = _STATUS_LABELS.get(job.status, job.status or "未知")
    lines = [f"任务ID: {job.job_id}", f"状态: {label} ({job.status})"]
    if job.phase:
        lines.append(f"阶段: {job.phase}")
    if job.progress:
        percent = job.progress.get("percent")
        if isinstance(percent, (int, float)) and not isinstance(percent, bool):
            lines.append(f"进度: {percent}%")
    if job.error:
        code = job.error.get("code")
        message = job.error.get("message")
        parts = [str(part) for part in (code, message) if part not in (None, "")]
        if parts:
            lines.append("错误: " + " — ".join(parts))
    if job.files:
        translated = sum(1 for item in job.files if item.kind == "translated")
        bilingual = sum(1 for item in job.files if item.kind == "bilingual")
        lines.append(f"结果文件: 单语译图 {translated} 张，双语对照 {bilingual} 张")
    if job.status == "succeeded":
        lines.append(f"取图：/译图 单语 {job.job_id} 或 /译图 双语 {job.job_id}")
    elif job.status in {"queued", "running"}:
        lines.append(f"取消：/译图 取消 {job.job_id}")
    return "\n".join(lines)


def format_service_error(exc: ServiceError) -> str:
    if exc.status == 401 or exc.code == "unauthorized":
        return "翻译服务令牌无效，请检查插件配置。"
    if exc.status == 404 or exc.code in {"job_not_found", "file_not_found"}:
        return "任务不存在或已过期。"
    if exc.status == 409 or exc.code == "job_not_cancelable":
        return "任务已结束，无法取消；可用 /译图 状态 查看。"
    if exc.status == 413 or exc.code in {"image_too_large", "job_too_large"}:
        return "图片或任务总大小超过服务限制。"
    if exc.status == 429 or exc.code == "queue_full":
        return "翻译队列已满，请稍后再试。"
    if exc.code == "network_error":
        return "无法连接翻译服务，请稍后再试。"
    if exc.code == "validation_failed":
        return f"提交失败：{exc.message}"
    return f"翻译服务错误（{exc.code}）：{exc.message}"


def format_usage() -> str:
    return "\n".join(
        [
            "用法：",
            "/译图 [语言] — 引用含图消息提交翻译",
            "/译图 单语 [任务ID] — 获取单语译图（别名：/译图 译文）",
            "/译图 双语 [任务ID] — 获取双语对照图",
            "/译图 状态 [任务ID] — 查看任务状态",
            "/译图 取消 [任务ID] — 取消任务",
            "引用机器人回执消息时可省略任务ID。",
        ]
    )
