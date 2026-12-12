import json
import logging
from pathlib import Path
from unittest.mock import patch

from pytest import CaptureFixture

from fluxly.services.logger.config import LoggerConfig
from fluxly.services.logger.logger import LoggerService


def test_log_values_are_literal_in_each_sink(
    tmp_path: Path, capsys: CaptureFixture[str]
) -> None:
    log_path = tmp_path / "workflow.jsonl"
    handler = logging.StreamHandler()
    handler.terminator = ""
    context = "run-{42}-<red>"
    message = "Ada <ada@example.com>\n" + r'<red>{"path": "C:\data"}</red>'

    service = LoggerService(config=LoggerConfig(file=str(log_path)))
    service.add_handler(handler)
    service.set_extra_params({"run": context})
    try:
        service.info(message)
    finally:
        service.remove_handler(handler)
        service.config = LoggerConfig()
        service.configure()

    out, err = capsys.readouterr()
    assert err == out
    expected = [f"INFO - run={context} - {line}" for line in message.splitlines()]
    assert [line.partition(" - ")[2] for line in out.splitlines()] == expected

    serialized = json.loads(log_path.read_text(encoding="utf-8"))
    assert serialized["record"]["message"] == message
    assert serialized["record"]["extra"] == {"run": context}
    assert serialized["text"] == out


def test_run_log_context_does_not_reconfigure_the_sinks(
    capsys: CaptureFixture[str],
) -> None:
    with patch.object(LoggerService, "configure") as configure:
        first = LoggerService(config=LoggerConfig())
        second = LoggerService(config=LoggerConfig())
        first.set_extra_params({"run_id": "first"})
        second.set_extra_params({"run_id": "second"})
        first.info("first message")
        second.info("second message")
        configure.assert_not_called()

    out, err = capsys.readouterr()
    assert not err
    assert "run_id=first - first message" in out
    assert "run_id=second - second message" in out
