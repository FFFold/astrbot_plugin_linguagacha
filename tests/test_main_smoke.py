from types import SimpleNamespace

import pytest

pytest.importorskip("astrbot")

from astrbot.api.message_components import Image, Plain, Reply

import main


def test_plugin_class_and_handler_exist():
    assert hasattr(main, "LinguaGachaPlugin")
    handler = getattr(main.LinguaGachaPlugin, "yitu", None)
    assert handler is not None


def test_extract_quoted_message_reads_reply_text_and_images():
    job_id = "a" * 32
    reply = Reply(
        id="msg-1",
        chain=[Plain(f"任务ID: {job_id}"), Image(file="http://example.invalid/1.jpg")],
        message_str=f"任务ID: {job_id}",
    )
    event = SimpleNamespace(get_messages=lambda: [reply])

    text, images = main.extract_quoted_message(event)

    assert job_id in text
    assert len(images) == 1


def test_extract_quoted_message_without_reply_returns_empty():
    event = SimpleNamespace(get_messages=lambda: [])
    assert main.extract_quoted_message(event) == ("", [])
