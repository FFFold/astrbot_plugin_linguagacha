import pytest

from linguagacha.language import LanguageError, language_display, normalize_language, supported_languages_text


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("日语", "JA"),
        ("ja", "JA"),
        ("日本語", "JA"),
        ("繁體中文", "ZH-HANT"),
        ("zh-hant", "ZH-HANT"),
        ("english", "EN"),
        ("简体中文", "ZH"),
        ("ZH", "ZH"),
    ],
)
def test_normalize_language_aliases(value, expected):
    assert normalize_language(value) == expected


def test_normalize_language_uses_default_for_blank():
    assert normalize_language(None) == "ZH"
    assert normalize_language("  ", "EN") == "EN"


def test_normalize_language_rejects_unknown():
    with pytest.raises(LanguageError):
        normalize_language("不存在的语言")


def test_language_display_and_listing():
    assert language_display("ZH") == "简体中文"
    assert language_display("JA") == "日语"
    text = supported_languages_text()
    assert "ZH" in text
    assert "日语" in text
