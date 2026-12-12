import argparse
import subprocess
from datetime import date, datetime, timezone

from check_release_notes import LATEST, NOTES, Entries, parse_notes
from compute_next_version import parse_release_version
from record_release_note import update_file


def split_latest(text: str) -> tuple[list[str], list[str], list[str]]:
    lines = text.splitlines()
    start = next(
        i + 1
        for i, line in enumerate(lines)
        if line.startswith("## ") and line[3:].strip() == LATEST
    )
    end = next(
        (i for i in range(start, len(lines)) if lines[i].startswith("## ")), len(lines)
    )
    return lines[:start], lines[start:end], lines[end:]


def select_entries(lines: list[str], entries: Entries, *, include: bool) -> list[str]:
    categories: dict[str, list[str]] = {}
    category = ""
    for line in lines:
        if line.startswith("### "):
            category = line[4:].strip()
        elif line.startswith(("* ", "- ")):
            if ((category, line[2:].strip()) in entries) == include:
                categories.setdefault(category, []).append(line)

    return [
        line
        for category, bullets in categories.items()
        for line in ["", f"### {category}", "", *bullets]
    ]


def archive_notes(current: str, tagged: str, version: str, released_on: date) -> str:
    current_sections = parse_notes(current)
    if version in current_sections:
        return current

    latest = current_sections[LATEST]
    archived = {
        entry
        for name, entries in current_sections.items()
        if name != LATEST
        for entry in entries
    }
    shipped = parse_notes(tagged)[LATEST] - (archived - latest)
    prefix, pending, history = split_latest(current)
    _, tagged_pending, _ = split_latest(tagged)

    updated = [
        *prefix,
        *select_entries(pending, shipped, include=False),
        "",
        f"## {version} ({released_on.isoformat()})",
        *select_entries(tagged_pending, shipped, include=True),
    ]
    if history:
        updated.extend(["", *history])
    return "\n".join(updated) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Archive notes from a published tag.")
    parser.add_argument("tag", help="The published Git tag")
    tag = parser.parse_args().tag
    version = ".".join(map(str, parse_release_version(tag)))
    tagged = subprocess.check_output(
        ["git", "show", f"refs/tags/{tag}:{NOTES}"], encoding="utf-8"
    )
    published_on = datetime.now(timezone.utc).date()
    update_file(
        "main",
        f"📝 Archive release notes for {tag}",
        lambda current: archive_notes(current, tagged, version, published_on),
    )


if __name__ == "__main__":
    main()
