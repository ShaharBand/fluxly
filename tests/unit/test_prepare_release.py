import runpy
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / ".github/scripts"


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], encoding="utf-8").strip()


@pytest.fixture
def release_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    prepare_tag = runpy.run_path(str(SCRIPTS / "prepare_release.py"))["prepare_tag"]
    monkeypatch.chdir(tmp_path)
    git("init", "--initial-branch=main")
    git("config", "user.name", "Release Test")
    git("config", "user.email", "release@example.com")
    git("config", "commit.gpgsign", "false")
    git("config", "tag.gpgSign", "false")
    git("commit", "--allow-empty", "-m", "Released")
    git("tag", "v0.4.0")
    git("commit", "--allow-empty", "-m", "Unreleased change")
    return prepare_tag


def test_new_release_tags_the_current_commit(release_repo) -> None:
    head = git("rev-parse", "HEAD")
    assert release_repo("minor") == "v0.5.0"
    assert git("rev-parse", "v0.5.0^{commit}") == head


def test_retry_builds_the_original_tag_without_bumping(release_repo) -> None:
    tagged_commit = git("rev-parse", "v0.4.0")
    assert git("rev-parse", "HEAD") != tagged_commit
    assert release_repo("minor", "v0.4.0") == "v0.4.0"
    assert git("rev-parse", "HEAD") == tagged_commit
    assert git("tag", "--list") == "v0.4.0"


def test_retry_requires_a_tag_in_the_selected_history(release_repo) -> None:
    git("switch", "-c", "other")
    git("commit", "--allow-empty", "-m", "Unmerged change")
    git("tag", "v0.5.0")
    git("switch", "main")
    with pytest.raises(ValueError, match="must exist in the selected branch"):
        release_repo("patch", "v0.5.0")


def test_retry_requires_a_canonical_release_tag(release_repo) -> None:
    with pytest.raises(ValueError, match="Use the existing tag name"):
        release_repo("patch", "0.4.0")
