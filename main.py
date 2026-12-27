from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import astrbot.api.message_components as Comp
from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, MessageChain, filter
from astrbot.api.star import Context, Star
from astrbot.core.message.message_event_result import MessageEventResult
from astrbot.core.star.filter.command import GreedyStr

from linguagacha.client import ServiceError, TranslationClient
from linguagacha.commands import (
    CancelAction,
    CommandError,
    FetchAction,
    StatusAction,
    SubmitAction,
    parse_command_args,
)
from linguagacha.config import PluginConfig
from linguagacha.images import build_upload_filename
from linguagacha.receipt import (
    extract_task_id,
    format_job_status,
    format_receipt,
    format_service_error,
    format_usage,
)
from linguagacha.tracker import DownloadedFile, JobTracker

CONFIG_ERROR_MESSAGE = "插件未配置翻译服务令牌或地址，请检查插件配置。"


def _find_reply(event: AstrMessageEvent) -> Comp.Reply | None:
    return next((item for item in event.get_messages() if isinstance(item, Comp.Reply)), None)


def _reply_text(reply: Comp.Reply) -> str:
    chain = reply.chain or []
    text = reply.message_str if isinstance(reply.message_str, str) else ""
    if not text.strip():
        text = "\n".join(
            item.text for item in chain if isinstance(item, Comp.Plain) and isinstance(item.text, str)
        )
    return text


def extract_quoted_message(event: AstrMessageEvent) -> tuple[str, list[Comp.Image]]:
    reply = _find_reply(event)
    if reply is None:
        return "", []
    chain = reply.chain or []
    images = [item for item in chain if isinstance(item, Comp.Image)]
    return _reply_text(reply), images


async def load_webchat_quoted_images(message_id: int) -> list[Comp.Image]:
    try:
        from astrbot.core import db_helper

        record = await db_helper.get_platform_message_history_by_id(message_id)
        if record is None or not isinstance(record.content, dict):
            return []
        parts = record.content.get("message")
        if not isinstance(parts, list):
            return []
        images: list[Comp.Image] = []
        for part in parts:
            if not isinstance(part, dict) or part.get("type") != "image":
                continue
            attachment_id = part.get("attachment_id")
            if not attachment_id:
                continue
            attachment = await db_helper.get_attachment_by_id(str(attachment_id))
            path = getattr(attachment, "path", None)
            if path:
                images.append(Comp.Image.fromFileSystem(path))
        return images
    except Exception:
        logger.warning("Failed to resolve WebChat quoted images for message %s", message_id, exc_info=True)
        return []


async def extract_quoted_images(
    event: AstrMessageEvent,
    reply: Comp.Reply | None = None,
) -> list[Comp.Image]:
    reply = reply if reply is not None else _find_reply(event)
    if reply is None:
        return []
    images = [item for item in (reply.chain or []) if isinstance(item, Comp.Image)]
    if images:
        return images
    platform = event.get_platform_name() if hasattr(event, "get_platform_name") else ""
    if platform != "webchat":
        return []
    raw_id = str(reply.id or "")
    if not raw_id.isdigit():
        return []
    return await load_webchat_quoted_images(int(raw_id))


class LinguaGachaPlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.context = context
        self.config = config
        self._cfg = PluginConfig.from_dict(config)
        self._client = TranslationClient(self._cfg.base_url, self._cfg.token)
        self._tracker = JobTracker(
            self._client,
            poll_interval_seconds=self._cfg.poll_interval_seconds,
            poll_timeout_seconds=self._cfg.poll_timeout_seconds,
            deliver_images=self._deliver_images,
            notify_text=self._notify_text,
        )

    @filter.command("译图")
    async def yitu(self, event: AstrMessageEvent, args: GreedyStr):
        """引用含图消息翻译图片；支持单语/译文/双语取图、状态、取消。"""
        result = await self._handle(event, str(args))
        yield result
        event.stop_event()

    async def _handle(self, event: AstrMessageEvent, args: str) -> MessageEventResult:
        if not self._cfg.token or not self._cfg.base_url.startswith(("http://", "https://")):
            return event.plain_result(CONFIG_ERROR_MESSAGE)

        reply = _find_reply(event)
        quoted_text = _reply_text(reply) if reply is not None else ""
        quoted_images = await extract_quoted_images(event, reply)
        quoted_task_id = extract_task_id(quoted_text)
        try:
            action = parse_command_args(args, quoted_task_id=quoted_task_id)
        except CommandError as exc:
            return event.plain_result(str(exc))

        try:
            if isinstance(action, SubmitAction):
                return await self._submit(event, action, quoted_images)
            if isinstance(action, FetchAction):
                return await self._fetch_images(event, action)
            if isinstance(action, StatusAction):
                return await self._status(event, action)
            if isinstance(action, CancelAction):
                return await self._cancel(event, action)
        except ServiceError as exc:
            return event.plain_result(format_service_error(exc))
        except Exception:
            logger.exception("LinguaGacha plugin command failed")
            return event.plain_result("处理译图指令失败，请稍后再试。")
        return event.plain_result(format_usage())

    async def _submit(
        self,
        event: AstrMessageEvent,
        action: SubmitAction,
        quoted_images: list[Comp.Image],
    ) -> MessageEventResult:
        if not quoted_images:
            return event.plain_result(format_usage())
        language = action.language or self._cfg.default_language
        files: list[tuple[str, bytes]] = []
        try:
            for index, image in enumerate(quoted_images, start=1):
                path = Path(await image.convert_to_file_path())
                data = await asyncio.to_thread(path.read_bytes)
                name = build_upload_filename(index, path.name, data)
                files.append((name, data))
        except Exception:
            logger.warning("Failed to read quoted images", exc_info=True)
            return event.plain_result("读取引用消息中的图片失败，请重新发送图片后再试。")

        job_id = await self._client.submit_job(
            files,
            language,
            output="both",
            include_glossary=False,
        )
        self._tracker.track(job_id, event.unified_msg_origin, language)
        return event.plain_result(format_receipt(job_id, language))

    async def _fetch_images(self, event: AstrMessageEvent, action: FetchAction) -> MessageEventResult:
        if not action.task_id:
            return event.plain_result(format_usage())
        job = await self._client.get_job(action.task_id)
        if job.status != "succeeded":
            return event.plain_result(format_job_status(job))
        selected = [item for item in job.files if item.kind == action.kind]
        if not selected:
            label = "单语译图" if action.kind == "translated" else "双语对照图"
            return event.plain_result(f"任务已完成，但没有可用的{label}。")
        images = []
        for item in selected:
            data = await self._client.download_file(item.url)
            images.append(Comp.Image.fromBytes(data))
        return event.chain_result(images)

    async def _status(self, event: AstrMessageEvent, action: StatusAction) -> MessageEventResult:
        if not action.task_id:
            return event.plain_result(format_usage())
        job = await self._client.get_job(action.task_id)
        return event.plain_result(format_job_status(job))

    async def _cancel(self, event: AstrMessageEvent, action: CancelAction) -> MessageEventResult:
        if not action.task_id:
            return event.plain_result(format_usage())
        self._tracker.mark_cancel_requested(action.task_id)
        status = await self._client.cancel_job(action.task_id)
        if status == "running":
            return event.plain_result(
                f"已请求取消任务 {action.task_id}，任务将在宽限期后终止；"
                f"可用 /译图 状态 {action.task_id} 查看。"
            )
        if status == "canceled":
            return event.plain_result(f"已取消任务 {action.task_id}。")
        return event.plain_result(f"已提交取消请求，任务 {action.task_id} 当前状态：{status}")

    async def _deliver_images(self, umo: str, files: list[DownloadedFile]) -> None:
        if not files:
            return
        chain = MessageChain(chain=[Comp.Image.fromBytes(item.data) for item in files])
        if await self.context.send_message(umo, chain) is False:
            raise RuntimeError(f"No platform found for session {umo}")

    async def _notify_text(self, umo: str, text: str) -> None:
        if await self.context.send_message(umo, MessageChain().message(text)) is False:
            raise RuntimeError(f"No platform found for session {umo}")

    async def terminate(self):
        await self._tracker.stop()
        await self._client.close()
