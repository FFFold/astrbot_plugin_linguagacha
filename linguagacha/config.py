from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from .language import LanguageError, normalize_language

DEFAULT_BASE_URL = "http://100.87.49.15:9405"
DEFAULT_LANGUAGE = "ZH"
DEFAULT_POLL_INTERVAL_SECONDS = 5.0
DEFAULT_POLL_TIMEOUT_SECONDS = 1860.0


@dataclass(frozen=True)
class PluginConfig:
    base_url: str
    token: str
    default_language: str
    poll_interval_seconds: float
    poll_timeout_seconds: float

    @classmethod
    def from_dict(cls, config: Mapping[str, object]) -> PluginConfig:
        section = config.get("service")
        service = section if isinstance(section, Mapping) else {}

        base_url = str(service.get("base_url") or DEFAULT_BASE_URL).strip().rstrip("/")
        token = str(service.get("token") or "").strip()

        raw_language = service.get("default_language")
        try:
            default_language = normalize_language(
                raw_language if isinstance(raw_language, str) else None,
                DEFAULT_LANGUAGE,
            )
        except LanguageError:
            default_language = DEFAULT_LANGUAGE

        poll_interval = _positive_float(service.get("poll_interval_seconds"), DEFAULT_POLL_INTERVAL_SECONDS)
        if poll_interval < 1.0:
            poll_interval = 1.0
        poll_timeout = _positive_float(service.get("poll_timeout_seconds"), DEFAULT_POLL_TIMEOUT_SECONDS)
        if poll_timeout <= poll_interval:
            poll_timeout = DEFAULT_POLL_TIMEOUT_SECONDS

        return cls(
            base_url=base_url,
            token=token,
            default_language=default_language,
            poll_interval_seconds=poll_interval,
            poll_timeout_seconds=poll_timeout,
        )


def _positive_float(value: object, default: float) -> float:
    try:
        result = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    if result != result or result in (float("inf"), float("-inf")):
        return default
    return result if result > 0 else default
