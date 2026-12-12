import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import pytest

TEST_PATH = Path(__file__).resolve()
SMOKE_EXAMPLE = TEST_PATH.with_name("quickstart.py")
WORKING_DIRECTORY = (
    SMOKE_EXAMPLE.parent if SMOKE_EXAMPLE.is_file() else TEST_PATH.parents[2]
)
SCRIPT_ARGS = (
    ["quickstart.py"] if SMOKE_EXAMPLE.is_file() else ["-m", "examples.quickstart"]
)
COMMAND = [sys.executable, "-X", "utf8", *SCRIPT_ARGS]

PENDING_STATUSES = {"WAITING", "IN_PROGRESS"}


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [*COMMAND, "contacts", *args],
        cwd=WORKING_DIRECTORY,
        capture_output=True,
        encoding="utf-8",
        timeout=15,
    )


def test_quickstart_cli() -> None:
    result = run_cli("--min-name-length", "1")
    assert result.returncode == 0, result.stderr
    assert "2 accepted, 1 rejected" in result.stdout
    assert "Ada <ada@example.com>" in result.stdout
    assert not result.stderr

    invalid = run_cli("--min-name-length", "0")
    assert invalid.returncode != 0
    error_output = invalid.stdout + invalid.stderr
    assert "min_name_length" in error_output.replace("-", "_")
    assert "Executing - Node:" not in invalid.stdout

    failed = run_cli("--fail-report")
    assert failed.returncode == 1
    assert "contact report failed on purpose" in failed.stdout


def request_json(
    url: str, payload: dict[str, Any] | None = None
) -> tuple[int, dict[str, Any]]:
    request = Request(url)
    if payload is not None:
        request = Request(
            url,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
    try:
        with urlopen(request, timeout=1) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        with error:
            return error.code, json.load(error)


@pytest.fixture
def api_url(tmp_path: Path) -> Iterator[str]:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    env = {
        **os.environ,
        "QUICKSTART_PORT": str(port),
    }
    log_path = tmp_path / "api.log"
    with (
        log_path.open("wb") as logs,
        subprocess.Popen(
            COMMAND,
            cwd=WORKING_DIRECTORY,
            env=env,
            stdout=logs,
            stderr=subprocess.STDOUT,
        ) as process,
    ):
        try:
            deadline = time.monotonic() + 15
            while process.poll() is None and time.monotonic() < deadline:
                try:
                    if request_json(f"{url}/health") == (200, {"status": "ok"}):
                        break
                except URLError:
                    pass
                time.sleep(0.05)
            else:
                pytest.fail(
                    f"API did not start:\n{log_path.read_text(encoding='utf-8')}"
                )
            yield url
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


def finish_run(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    status, submitted = request_json(f"{url}/contacts/run", payload)
    assert status == 202
    assert submitted["status"] in PENDING_STATUSES
    assert submitted["executions"] is None

    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        status, run = request_json(f"{url}/runs/{submitted['run_id']}")
        assert status == 200
        if run["status"] not in PENDING_STATUSES:
            return run
        time.sleep(0.05)
    pytest.fail(f"Run did not finish: {submitted['run_id']}")


def test_quickstart_api(api_url: str) -> None:
    status, error = request_json(f"{api_url}/contacts/run", {"min_name_length": 0})
    assert status == 422
    assert "min_name_length" in str(error["detail"])
    assert "run_id" not in error

    success = finish_run(api_url, {"min_name_length": 1})
    assert success["status"] == "COMPLETED"
    executions = success["executions"][-1]["output"]["node_to_executions"]
    assert executions["report"][-1]["output"] == {
        "accepted_count": 2,
        "rejected_count": 1,
    }

    second = finish_run(api_url, {"min_name_length": 4})
    assert second["run_id"] != success["run_id"]
    assert second["status"] == "COMPLETED"
    assert second["executions"][-1]["output"]["node_to_executions"]["report"][-1][
        "output"
    ] == {
        "accepted_count": 0,
        "rejected_count": 3,
    }

    failed = finish_run(api_url, {"fail_report": True})
    assert failed["status"] == "FAILED"
    executions = failed["executions"][-1]["output"]["node_to_executions"]
    assert executions["clean"][-1]["output"]["accepted"]
    assert (
        executions["report"][-1]["error"]["exception_message"]
        == "contact report failed on purpose"
    )
