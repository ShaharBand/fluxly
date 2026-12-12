import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path

import fluxly


def test_base_install() -> None:
    assert fluxly.__file__ is not None
    assert Path(sys.prefix).resolve() in Path(fluxly.__file__).resolve().parents
    assert find_spec("diagrams") is None


def test_rendered_diagram(tmp_path: Path) -> None:
    script = Path(__file__).with_name("quickstart.py")
    subprocess.run(
        [sys.executable, str(script), "contacts", "--auto-generate-md"],
        cwd=tmp_path,
        check=True,
        timeout=30,
    )
    image = tmp_path / "workflow_diagram.png"
    markdown = tmp_path / "workflow_documentation.md"
    assert image.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert "![Nodes Diagram](<workflow_diagram.png>)" in markdown.read_text(
        encoding="utf-8"
    )
