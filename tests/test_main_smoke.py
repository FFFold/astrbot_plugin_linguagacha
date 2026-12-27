from types import SimpleNamespace

import pytest

pytest.importorskip("astrbot")

from astrbot.api.event import MessageChain
from astrbot.api.message_components import Image, Plain, Reply

import main
from linguagacha.commands import CancelAction, SubmitAction
from linguagacha.config import PluginConfig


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


async def test_extract_quoted_images_falls_back_to_webchat_history(monkeypatch):
    reply = Reply(id="10", chain=[], message_str="")
    event = SimpleNamespace(get_messages=lambda: [reply], get_platform_name=lambda: "webchat")
    sentinel = [object()]

    async def fake_loader(message_id):
        assert message_id == 10
        return sentinel

    monkeypatch.setattr(main, "load_webchat_quoted_images", fake_loader)

    assert await main.extract_quoted_images(event) is sentinel


async def test_extract_quoted_images_skips_webchat_fallback_on_other_platform(monkeypatch):
    reply = Reply(id="10", chain=[], message_str="")
    event = SimpleNamespace(get_messages=lambda: [reply], get_platform_name=lambda: "aiocqhttp")

    async def fake_loader(message_id):
        raise AssertionError("fallback must not run on non-webchat platforms")

    monkeypatch.setattr(main, "load_webchat_quoted_images", fake_loader)

    assert await main.extract_quoted_images(event) == []


class FakeTracker:
    def __init__(self):
        self.marked = []
        self.tracked = []

    def mark_cancel_requested(self, job_id):
        self.marked.append(job_id)

    def track(self, job_id, umo, language):
        self.tracked.append((job_id, umo, language))


class FakeContext:
    def __init__(self, send_result):
        self.send_result = send_result
        self.sent = []

    async def send_message(self, umo, chain):
        self.sent.append((umo, chain))
        return self.send_result


class FakeEvent:
    def __init__(self):
        self.unified_msg_origin = "session-1"

    def plain_result(self, text):
        return ("plain", text)


class FakeImage:
    def __init__(self, path):
        self.path = path

    async def convert_to_file_path(self):
        return str(self.path)


class FakeClient:
    def __init__(self, cancel_status="canceled"):
        self.cancel_status = cancel_status
        self.submitted = []

    async def cancel_job(self, job_id):
        return self.cancel_status

    async def submit_job(self, images, target_language, *, output="both", include_glossary=False):
        self.submitted.append((images, target_language, output, include_glossary))
        return "b" * 32


@pytest.mark.parametrize("status", ["canceled", "running"])
async def test_cancel_marks_tracker_for_queued_and_running(status):
    plugin = SimpleNamespace(_client=FakeClient(status), _tracker=FakeTracker())
    job_id = "a" * 32
    result = await main.LinguaGachaPlugin._cancel(plugin, FakeEvent(), CancelAction(job_id))
    assert result[0] == "plain"
    assert plugin._tracker.marked == [job_id]


async def test_deliver_images_raises_when_send_message_returns_false():
    plugin = SimpleNamespace(context=FakeContext(False))
    from linguagacha.tracker import DownloadedFile

    with pytest.raises(RuntimeError):
        await main.LinguaGachaPlugin._deliver_images(
            plugin,
            "session-1",
            [DownloadedFile("1.jpg", "image/jpeg", b"data")],
        )


async def test_deliver_images_sends_chain_when_platform_found():
    context = FakeContext(True)
    plugin = SimpleNamespace(context=context)
    from linguagacha.tracker import DownloadedFile

    await main.LinguaGachaPlugin._deliver_images(
        plugin,
        "session-1",
        [DownloadedFile("1.jpg", "image/jpeg", b"data")],
    )
    assert len(context.sent) == 1
    umo, chain = context.sent[0]
    assert umo == "session-1"
    assert isinstance(chain, MessageChain)
    assert len(chain.chain) == 1


async def test_submit_normalizes_image_names_and_preserves_order(tmp_path):
    extensionless = tmp_path / "photo"
    extensionless.write_bytes(b"\xff\xd8\xffjpeg")
    chinese = tmp_path / "漫画.png"
    chinese.write_bytes(b"\x89PNG\r\n\x1a\npng")

    event = FakeEvent()
    client = FakeClient()
    tracker = FakeTracker()
    plugin = SimpleNamespace(
        _cfg=PluginConfig.from_dict({"service": {"token": "t"}}),
        _client=client,
        _tracker=tracker,
    )
    result = await main.LinguaGachaPlugin._submit(
        plugin,
        event,
        SubmitAction(None),
        [FakeImage(extensionless), FakeImage(chinese)],
    )

    assert result[0] == "plain"
    images, language, output, include_glossary = client.submitted[0]
    assert images == [
        ("image-1.jpg", b"\xff\xd8\xffjpeg"),
        ("漫画.png", b"\x89PNG\r\n\x1a\npng"),
    ]
    assert language == "ZH"
    assert output == "both"
    assert include_glossary is False
    assert tracker.tracked == [("b" * 32, "session-1", "ZH")]
