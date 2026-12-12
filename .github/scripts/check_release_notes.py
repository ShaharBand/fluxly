import argparse
import json
import os
import re
import subprocess
from datetime import date
from pathlib import Path

NOTES = "release-notes.md"
LATEST = "Latest Changes"
CATEGORIES = {
    "Breaking Changes",
    "Features",
    "Fixes",
    "Refactors",
    "Docs",
    "Internal",
    "Upgrades",
}
RELEASE = re.compile(r"(\d+\.\d+\.\d+) \((\d{4}-\d{2}-\d{2})\)")

Entries = set[tuple[str, str]]


def parse_notes(text: str) -> dict[str, Entries]:
    lines = text.splitlines()
    if not lines or lines[0] != "# Release Notes":
        raise ValueError("Start with '# Release Notes'.")

    sections: dict[str, Entries] = {}
    section = category = ""
    categories: set[str] = set()
    for number, line in enumerate(lines[1:], start=2):
        if not line.strip():
            continue
        if line.startswith("## "):
            title = line[3:].strip()
            match = RELEASE.fullmatch(title)
            if not sections and title == LATEST:
                section = LATEST
            elif sections and match:
                section = match[1]
                date.fromisoformat(match[2])
            else:
                raise ValueError(
                    f"Line {number}: expected '## Latest Changes' first, then '## X.Y.Z (YYYY-MM-DD)'."
                )
            if section in sections:
                raise ValueError(f"Line {number}: duplicate release {section}.")
            sections[section] = set()
            category = ""
            categories.clear()
        elif section and line.startswith("### "):
            category = line[4:].strip()
            if category not in CATEGORIES or category in categories:
                raise ValueError(
                    f"Line {number}: use each category at most once: {', '.join(sorted(CATEGORIES))}."
                )
            categories.add(category)
        elif category and line.startswith(("* ", "- ")) and line[2:].strip():
            sections[section].add((category, line[2:].strip()))
        else:
            raise ValueError(
                f"Line {number}: put each note on a bullet under a category heading."
            )

    if not sections:
        raise ValueError("Add a '## Latest Changes' section.")
    return sections


def read_submission(body: str) -> tuple[str, str] | None:
    section = re.search(
        r"^## Release note[ \t]*\n(.*?)(?=^#{1,2} |\Z)",
        body.replace("\r\n", "\n"),
        flags=re.MULTILINE | re.DOTALL,
    )
    if not section:
        raise ValueError("Add the '## Release note' section from the PR template.")

    def field(name: str) -> str:
        values = re.findall(rf"^{name}:[ \t]*(.*)$", section[1], re.MULTILINE)
        if len(values) != 1:
            raise ValueError(f"Add exactly one '{name}:' line to '## Release note'.")
        return values[0].strip()

    category, note = field("Category"), field("Note")
    if category == "Release" and not note:
        return None
    if category not in CATEGORIES or not note:
        allowed = ", ".join(sorted(CATEGORIES))
        raise ValueError(f"Choose a category ({allowed}) and write a one-line note.")
    return category, note


def check_archive(text: str, base: str) -> None:
    current, previous = parse_notes(text), parse_notes(base)
    newest = next((version for version in current if version != LATEST), None)
    if (
        newest is None
        or newest in previous
        or not previous[LATEST]
        or current[LATEST]
        or current[newest] != previous[LATEST]
    ):
        raise ValueError("Move the pending notes into a new dated release section.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Check the PR's release note.")
    parser.add_argument("--base", required=True, help="Base commit for release PRs.")
    args = parser.parse_args()
    try:
        event = json.loads(
            Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8")
        )
        text = Path(NOTES).read_text(encoding="utf-8")
        if read_submission(event["pull_request"]["body"] or "") is None:
            base = subprocess.check_output(
                ["git", "show", f"{args.base}:{NOTES}"], encoding="utf-8"
            )
            check_archive(text, base)
        else:
            parse_notes(text)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Release note: {error}\n")


if __name__ == "__main__":
    main()
