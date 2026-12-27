from __future__ import annotations

import re
from dataclasses import dataclass

from .language import LanguageError, normalize_language, supported_languages_text
from .receipt import format_usage

_TASK_ID_RE = re.compile(r"[0-9a-fA-F]{32}")
_KIND_ACTIONS = {"单语": "translated", "译文": "translated", "双语": "bilingual"}


@dataclass(frozen=True)
class SubmitAction:
    language: str | None


@dataclass(frozen=True)
class FetchAction:
    kind: str
    task_id: str | None


@dataclass(frozen=True)
class StatusAction:
    task_id: str | None


@dataclass(frozen=True)
class CancelAction:
    task_id: str | None


class CommandError(ValueError):
    pass


CommandAction = SubmitAction | FetchAction | StatusAction | CancelAction


def parse_command_args(args: str, *, quoted_task_id: str | None = None) -> CommandAction:
    normalized = " ".join(args.strip().split())
    tokens = normalized.split()
    if not tokens:
        return SubmitAction(None)

    first = tokens[0].casefold()
    if first in _KIND_ACTIONS:
        return FetchAction(_KIND_ACTIONS[first], _resolve_task_id(tokens, quoted_task_id))
    if first == "状态":
        return StatusAction(_resolve_task_id(tokens, quoted_task_id))
    if first == "取消":
        return CancelAction(_resolve_task_id(tokens, quoted_task_id))

    try:
        language = normalize_language(normalized)
    except LanguageError as exc:
        raise CommandError(
            f"无法识别的目标语言或子命令：{normalized}。\n可用语言：{supported_languages_text()}\n{format_usage()}"
        ) from exc
    return SubmitAction(language)


def _resolve_task_id(tokens: list[str], quoted_task_id: str | None) -> str:
    if len(tokens) > 2:
        raise CommandError(f"参数过多。\n{format_usage()}")
    raw = tokens[1] if len(tokens) == 2 else quoted_task_id
    if not raw:
        raise CommandError("缺少任务ID：请提供任务ID，或引用机器人的任务回执消息。")
    candidate = raw.strip()
    if not _TASK_ID_RE.fullmatch(candidate):
        raise CommandError("任务ID无效：应为32位十六进制字符串。")
    return candidate.lower()
