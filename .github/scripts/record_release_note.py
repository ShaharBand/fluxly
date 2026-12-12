import base64
import json
import os
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from check_release_notes import LATEST, NOTES, parse_notes, read_submission


def add_entry(text: str, category: str, entry: str, pr_link: str) -> str:
    parse_notes(text)
    if f" PR {pr_link} by " in text:
        return text  # Retries must not add another entry, even after a release.

    lines = text.splitlines()
    latest = next(
        i
        for i, line in enumerate(lines)
        if line.startswith("## ") and line[3:].strip() == LATEST
    )
    end = next(
        (i for i in range(latest + 1, len(lines)) if lines[i].startswith("## ")),
        len(lines),
    )
    heading = f"### {category}"
    start = next(
        (i for i in range(latest + 1, end) if lines[i].rstrip() == heading), None
    )
    if start is None:
        gap = [""] if lines[end - 1] else []
        lines[end:end] = [*gap, heading, "", f"* {entry}", ""]
    else:
        insert = next((i for i in range(start + 1, end) if lines[i]), end)
        lines.insert(insert, f"* {entry}")
    return "\n".join(lines).rstrip() + "\n"


def github(resource: str) -> Any:
    endpoint = f"repos/{os.environ['GITHUB_REPOSITORY']}/{resource}"
    return json.loads(
        subprocess.check_output(["gh", "api", endpoint], encoding="utf-8")
    )


def update_file(branch: str, message: str, edit: Callable[[str], str]) -> None:
    endpoint = f"repos/{os.environ['GITHUB_REPOSITORY']}/contents/{NOTES}"
    for _ in range(3):
        current = github(f"contents/{NOTES}?{urlencode({'ref': branch})}")
        text = base64.b64decode(current["content"]).decode("utf-8")
        updated = edit(text)
        if updated == text:
            return

        payload = {
            "branch": branch,
            "sha": current["sha"],
            "message": message,
            "content": base64.b64encode(updated.encode("utf-8")).decode("ascii"),
        }
        try:
            subprocess.run(
                ["gh", "api", "--method", "PUT", endpoint, "--input", "-"],
                input=json.dumps(payload),
                encoding="utf-8",
                capture_output=True,
                check=True,
            )
        except subprocess.CalledProcessError as error:
            if "HTTP 409" not in error.stderr:
                raise SystemExit(error.stderr.strip()) from error
        else:
            return
    raise SystemExit(f"{NOTES} changed during the update. Rerun this job.")


def merged_pull_requests(
    before: str, after: str, branch: str
) -> Iterator[dict[str, Any]]:
    commits = subprocess.check_output(
        ["git", "rev-list", "--first-parent", "--reverse", f"{before}..{after}", "--"],
        encoding="utf-8",
    )
    for sha in commits.splitlines():
        for pr in github(f"commits/{sha}/pulls"):
            if (
                pr["merged_at"]
                and pr["base"]["ref"] == branch
                and pr["merge_commit_sha"] == sha
            ):
                yield pr


def record(pr: dict[str, Any]) -> None:
    submission = read_submission(pr["body"] or "")
    if submission is None:
        return  # The release PR already moved the pending notes.
    category, note = submission
    number = pr["number"]
    author = pr["user"]
    pr_link = f"[#{number}]({pr['html_url']})"
    entry = f"{note} PR {pr_link} by [@{author['login']}]({author['html_url']})."
    update_file(
        pr["base"]["ref"],
        f"📝 Record release note for #{number}",
        lambda text: add_entry(text, category, entry, pr_link),
    )


def main() -> None:
    event = json.loads(
        Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8")
    )
    branch = event["ref"].removeprefix("refs/heads/")
    for pr in merged_pull_requests(event["before"], event["after"], branch):
        record(pr)


if __name__ == "__main__":
    main()
