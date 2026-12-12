import base64
import json
import os
import subprocess
from pathlib import Path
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


def update_file(
    branch: str, category: str, entry: str, pr_link: str, number: int
) -> None:
    endpoint = f"repos/{os.environ['GITHUB_REPOSITORY']}/contents/{NOTES}"
    for _ in range(3):
        response = subprocess.check_output(
            ["gh", "api", f"{endpoint}?{urlencode({'ref': branch})}"], encoding="utf-8"
        )
        current = json.loads(response)
        text = base64.b64decode(current["content"]).decode("utf-8")
        updated = add_entry(text, category, entry, pr_link)
        if updated == text:
            return

        payload = {
            "branch": branch,
            "sha": current["sha"],
            "message": f"📝 Record release note for #{number}",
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


def main() -> None:
    event = json.loads(
        Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8")
    )
    pr = event["pull_request"]
    submission = read_submission(pr["body"] or "")
    if submission is None:
        return  # The release PR already moved the pending notes.
    category, note = submission
    number = pr["number"]
    author = pr["user"]
    pr_link = f"[#{number}]({pr['html_url']})"
    entry = f"{note} PR {pr_link} by [@{author['login']}]({author['html_url']})."
    update_file(pr["base"]["ref"], category, entry, pr_link, number)


if __name__ == "__main__":
    main()
