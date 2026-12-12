import argparse
import os
import subprocess
from pathlib import Path

from compute_next_version import (
    compute_next_version,
    get_latest_tag_version,
    parse_release_version,
)


def prepare_tag(bump: str, retry_tag: str = "") -> str:
    if retry_tag:
        version = ".".join(map(str, parse_release_version(retry_tag)))
        tag = f"v{version}"
        if retry_tag != tag:
            raise ValueError(f"Use the existing tag name, e.g. {tag}.")

        ref = f"refs/tags/{tag}"
        result = subprocess.run(
            ["git", "merge-base", "--is-ancestor", ref, "HEAD"],
            capture_output=True,
        )
        if result.returncode:
            raise ValueError(f"Tag {tag} must exist in the selected branch's history.")
        subprocess.run(["git", "switch", "--detach", ref], check=True)
        return tag

    version = compute_next_version(get_latest_tag_version() or "0.0.0", bump)
    tag = f"v{version}"
    subprocess.run(["git", "tag", "-a", tag, "-m", f"Release {tag}"], check=True)
    return tag


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare the Git tag used by Hatch.")
    parser.add_argument("--bump", choices=["major", "minor", "patch"], default="patch")
    parser.add_argument("--retry-tag", default="", help="Build an existing vX.Y.Z tag.")
    args = parser.parse_args()
    try:
        tag = prepare_tag(args.bump, args.retry_tag)
    except (ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Could not prepare release: {error}\n")

    print(f"Building release {tag}")
    if output := os.environ.get("GITHUB_OUTPUT"):
        with Path(output).open("a", encoding="utf-8") as file:
            file.write(f"tag={tag}\n")


if __name__ == "__main__":
    main()
