import base64
import json
import runpy
import subprocess
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / ".github/scripts"
script = runpy.run_path(str(SCRIPTS / "check_release_notes.py"))
check_archive = script["check_archive"]
parse_notes = script["parse_notes"]
read_submission = script["read_submission"]
HEADER = "# Release Notes\n\n## Latest Changes\n\n"
FIX = "### Fixes\n\n* Fix API status.\n"
VERSION = "## 0.3.3 (2026-12-12)\n\n"
PR_LINK = "[#42](https://github.com/ShaharBand/fluxly/pull/42)"
ENTRY = f"Keep log output literal. PR {PR_LINK} by [@dev](https://github.com/dev)."


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    return runpy.run_path(str(SCRIPTS / "record_release_note.py"))


@pytest.fixture
def archive_notes(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    return runpy.run_path(str(SCRIPTS / "archive_release_notes.py"))["archive_notes"]


def test_current_notes_match_format() -> None:
    parse_notes((ROOT / "release-notes.md").read_text(encoding="utf-8"))


def test_read_release_note_from_pr_body() -> None:
    body = "## Summary\r\n\r\nExample\r\n\r\n## Release note\r\nCategory: Fixes\r\nNote: Keep log output literal.\r\n"
    assert read_submission(body) == ("Fixes", "Keep log output literal.")


def test_release_pull_request_archives_the_pending_notes() -> None:
    assert read_submission("## Release note\nCategory: Release\nNote:\n") is None
    check_archive(HEADER + VERSION + FIX, HEADER + FIX)


@pytest.mark.parametrize(
    "content",
    [
        HEADER + FIX,
        HEADER + FIX + VERSION + "### Docs\n\n* Edit an older release.\n",
        HEADER + "### Internal\n\n* Fix API status.\n",
        HEADER + VERSION + "### Fixes\n\n* Omit the pending fix.\n",
    ],
)
def test_release_marker_requires_a_real_archive(content: str) -> None:
    with pytest.raises(ValueError, match="Move the pending notes"):
        check_archive(content, HEADER + FIX)


@pytest.mark.parametrize(
    "body",
    [
        "## Summary\nCategory: Fixes\nNote: Fix status.\n",
        "## Release note\nCategory: Fixes\nNote:\n",
        "## Release note\nCategory: Unknown\nNote: A change.\n",
        "## Release note\nCategory: Fixes\nNote: First.\nNote: Second.\n",
    ],
)
def test_missing_or_malformed_pr_note_is_rejected(body: str) -> None:
    with pytest.raises(ValueError):
        read_submission(body)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("# Changelog\n", "Start with"),
        ("# Release Notes\n\n" + VERSION + FIX, "Latest Changes"),
        (HEADER + "### Other\n\n* Add a feature.\n", "category"),
        (HEADER + FIX + "### Fixes\n\n* Another fix.\n", "category"),
        (HEADER + "* Fix without a category.\n", "under a category"),
        (HEADER + FIX + VERSION + FIX + VERSION + FIX, "duplicate release"),
    ],
)
def test_malformed_notes_are_rejected(content: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_notes(content)


def test_recording_uses_the_right_category_and_does_not_duplicate(recorder) -> None:
    add_entry = recorder["add_entry"]
    text = HEADER + FIX + "\n" + VERSION + FIX
    recorded = add_entry(text, "Fixes", ENTRY, PR_LINK)
    assert parse_notes(recorded)["Latest Changes"] == {
        ("Fixes", "Fix API status."),
        ("Fixes", ENTRY),
    }
    assert recorded.split(VERSION)[1] == FIX
    assert add_entry(recorded, "Fixes", ENTRY, PR_LINK) == recorded

    archived = HEADER + VERSION + f"### Fixes\n\n* {ENTRY}\n"
    assert add_entry(archived, "Fixes", ENTRY, PR_LINK) == archived


def test_recording_creates_category_if_needed(recorder) -> None:
    text = recorder["add_entry"](HEADER + VERSION + FIX, "Fixes", ENTRY, PR_LINK)
    assert parse_notes(text)["Latest Changes"] == {("Fixes", ENTRY)}


def test_archive_keeps_notes_added_after_the_tag(archive_notes) -> None:
    docs = "### Docs\n\n* Explain setup.\n"
    history = "## 0.3.2 (2026-06-19)\n\n### Internal\n\n* Existing history.\n"
    tagged = HEADER + FIX + "\n" + docs + "\n" + history
    current = HEADER + FIX + f"* {ENTRY}\n\n" + docs + "\n" + history

    updated = archive_notes(current, tagged, "0.3.3", date(2026, 12, 12))

    assert updated == (
        HEADER
        + f"### Fixes\n\n* {ENTRY}\n\n"
        + VERSION
        + FIX
        + "\n"
        + docs
        + "\n"
        + history
    )
    assert archive_notes(updated, tagged, "0.3.3", date(2026, 12, 13)) == updated


def test_archive_does_not_repeat_notes_already_in_history(archive_notes) -> None:
    tagged = HEADER + FIX
    current = HEADER + VERSION + FIX

    updated = archive_notes(current, tagged, "0.3.4", date(2026, 12, 13))

    assert updated == HEADER + "## 0.3.4 (2026-12-13)\n\n" + VERSION + FIX


def test_push_finds_only_prs_merged_into_main_by_that_push(
    recorder, monkeypatch
) -> None:
    def pr(number, sha, *, branch="main", merged=True):
        return {
            "number": number,
            "merge_commit_sha": sha,
            "base": {"ref": branch},
            "merged_at": "2026-12-12T11:50:09Z" if merged else None,
        }

    responses = {
        "first": [pr(1, "first")],
        "direct": [],
        "rebased": [pr(2, "last"), pr(3, "rebased", branch="other")],
        "last": [pr(2, "last"), pr(4, "last", merged=False)],
    }

    def check_output(args, *, encoding):
        assert encoding == "utf-8"
        if args[0] == "git":
            assert args == [
                "git",
                "rev-list",
                "--first-parent",
                "--reverse",
                "start..last",
                "--",
            ]
            return "\n".join(responses)
        endpoint = args[-1]
        assert endpoint.startswith("repos/ShaharBand/fluxly/commits/")
        assert endpoint.endswith("/pulls")
        return json.dumps(responses[endpoint.split("/")[-2]])

    monkeypatch.setenv("GITHUB_REPOSITORY", "ShaharBand/fluxly")
    monkeypatch.setattr(subprocess, "check_output", check_output)
    prs = list(recorder["merged_pull_requests"]("start", "last", "main"))
    assert [item["number"] for item in prs] == [1, 2]


def test_update_retries_against_the_current_file(recorder, monkeypatch) -> None:
    def file_response(sha: str, text: str) -> str:
        return json.dumps(
            {"sha": sha, "content": base64.b64encode(text.encode()).decode()}
        )

    responses = iter(
        [
            file_response("old-sha", HEADER),
            file_response("new-sha", HEADER + FIX),
        ]
    )
    writes = []

    def put(args, *, input, **_kwargs):
        writes.append(json.loads(input))
        if len(writes) == 1:
            raise subprocess.CalledProcessError(1, args, stderr="gh: HTTP 409")

    monkeypatch.setenv("GITHUB_REPOSITORY", "ShaharBand/fluxly")
    monkeypatch.setattr(subprocess, "check_output", lambda *_, **_kw: next(responses))
    monkeypatch.setattr(subprocess, "run", put)
    recorder["update_file"](
        "main",
        "Record pull request #42",
        lambda text: recorder["add_entry"](text, "Fixes", ENTRY, PR_LINK),
    )

    assert [write["sha"] for write in writes] == ["old-sha", "new-sha"]
    updated = base64.b64decode(writes[-1]["content"]).decode()
    assert parse_notes(updated)["Latest Changes"] == {
        ("Fixes", "Fix API status."),
        ("Fixes", ENTRY),
    }
