from __future__ import annotations

from dataclasses import dataclass


class LanguageError(ValueError):
    pass


@dataclass(frozen=True)
class LanguageInfo:
    code: str
    display_name: str
    aliases: tuple[str, ...]


LANGUAGES: tuple[LanguageInfo, ...] = (
    LanguageInfo("ZH", "简体中文", ("简体中文", "中文", "简中", "zh", "zh-cn", "chinese", "chs")),
    LanguageInfo(
        "ZH-HANT",
        "繁体中文",
        ("繁体中文", "繁體中文", "繁中", "zh-hant", "zh-tw", "zh-hk", "traditional chinese", "cht"),
    ),
    LanguageInfo("EN", "英语", ("英语", "英文", "en", "english")),
    LanguageInfo("JA", "日语", ("日语", "日本語", "日文", "ja", "jp", "japanese")),
    LanguageInfo("KO", "韩语", ("韩语", "韩文", "한국어", "ko", "kr", "korean")),
    LanguageInfo("RU", "俄语", ("俄语", "俄文", "ru", "russian")),
    LanguageInfo("AR", "阿拉伯语", ("阿拉伯语", "阿语", "ar", "arabic")),
    LanguageInfo("DE", "德语", ("德语", "德文", "de", "german")),
    LanguageInfo("FR", "法语", ("法语", "法文", "fr", "french")),
    LanguageInfo("PL", "波兰语", ("波兰语", "pl", "polish")),
    LanguageInfo("ES", "西班牙语", ("西班牙语", "西语", "es", "spanish")),
    LanguageInfo("IT", "意大利语", ("意大利语", "意语", "it", "italian")),
    LanguageInfo("PT", "葡萄牙语", ("葡萄牙语", "葡语", "pt", "portuguese")),
    LanguageInfo("HU", "匈牙利语", ("匈牙利语", "匈语", "hu", "hungarian")),
    LanguageInfo("TR", "土耳其语", ("土耳其语", "土语", "tr", "turkish")),
    LanguageInfo("TH", "泰语", ("泰语", "th", "thai")),
    LanguageInfo("ID", "印尼语", ("印尼语", "印度尼西亚语", "id", "indonesian")),
    LanguageInfo("VI", "越南语", ("越南语", "越语", "vi", "vietnamese")),
)

_BY_CODE = {info.code: info for info in LANGUAGES}
_ALIASES: dict[str, str] = {}
for _info in LANGUAGES:
    _ALIASES[_info.code.casefold()] = _info.code
    for _alias in _info.aliases:
        _ALIASES[_alias.casefold()] = _info.code


def normalize_language(value: str | None, default: str = "ZH") -> str:
    raw = (value or "").strip()
    if not raw:
        raw = default
    code = _ALIASES.get(raw.casefold())
    if code is None:
        raise LanguageError(f"Unsupported language: {value!r}")
    return code


def language_display(code: str) -> str:
    info = _BY_CODE.get(code)
    return info.display_name if info is not None else code


def supported_languages_text() -> str:
    return "、".join(f"{info.display_name}({info.code})" for info in LANGUAGES)
