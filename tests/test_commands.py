import pytest

from linguagacha.commands import (
    CancelAction,
    CommandError,
    FetchAction,
    StatusAction,
    SubmitAction,
    parse_command_args,
)

JOB_A = "a" * 32
JOB_B = "b" * 32


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        ("", SubmitAction(None)),
        ("日语", SubmitAction("JA")),
        ("JA", SubmitAction("JA")),
        ("traditional chinese", SubmitAction("ZH-HANT")),
    ],
)
def test_parse_submit_args(args, expected):
    assert parse_command_args(args) == expected


@pytest.mark.parametrize(
    ("args", "quoted", "expected"),
    [
        ("单语", JOB_A, FetchAction("translated", JOB_A)),
        (f"译文 {JOB_A}", None, FetchAction("translated", JOB_A)),
        (f"双语 {JOB_A}", None, FetchAction("bilingual", JOB_A)),
        ("双语", JOB_A, FetchAction("bilingual", JOB_A)),
        (f"状态 {JOB_A}", None, StatusAction(JOB_A)),
        ("状态", JOB_A, StatusAction(JOB_A)),
        (f"取消 {JOB_A}", None, CancelAction(JOB_A)),
        ("取消", JOB_A, CancelAction(JOB_A)),
        (f"状态 {JOB_B}", JOB_A, StatusAction(JOB_B)),
    ],
)
def test_parse_command_actions(args, quoted, expected):
    assert parse_command_args(args, quoted_task_id=quoted) == expected


def test_case_insensitive_reserved_words():
    assert parse_command_args(f"状态 {JOB_A}") == StatusAction(JOB_A)
    assert parse_command_args(" JA ") == SubmitAction("JA")


@pytest.mark.parametrize("args", ["状态", "取消", "双语", "单语"])
def test_missing_task_id_raises_command_error(args):
    with pytest.raises(CommandError) as exc:
        parse_command_args(args)
    assert "任务ID" in str(exc.value)
    assert "回执" in str(exc.value)


def test_invalid_task_id_raises_command_error():
    with pytest.raises(CommandError) as exc:
        parse_command_args("双语 not-an-id")
    assert "任务ID" in str(exc.value)


def test_unknown_language_raises_command_error_with_supported_list():
    with pytest.raises(CommandError) as exc:
        parse_command_args("克林贡语")
    message = str(exc.value)
    assert "ZH" in message
    assert "日语" in message


def test_too_many_task_id_arguments_raises_command_error():
    with pytest.raises(CommandError):
        parse_command_args(f"状态 {JOB_A} extra")
