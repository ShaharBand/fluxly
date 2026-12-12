import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fluxly.core.docs_generator.generator import generate_workflow_documentation
from fluxly.core.node.node import Node
from fluxly.core.workflow.input import WorkflowInput
from fluxly.core.workflow.workflow import Workflow

DIAGRAM_IMPORT = "fluxly.core.docs_generator.utils.import_module"


class _NoopNode(Node):
    def _logic(self) -> None:
        return None


def _build_simple_workflow() -> Workflow:
    wf = Workflow(
        name="DocsGenWF",
        description="Docs generator test",
        version="0.1.0",
        inputs=WorkflowInput(auto_generate_md=False),
    )

    n1 = _NoopNode(name="A-test", description="First")
    n2 = _NoopNode(name="B-test", description="Second")

    wf.add_node(n1)
    wf.add_node(n2)
    wf.add_edge(n1, n2)

    return wf


class TestDocsGenerator(unittest.TestCase):
    def test_generate_workflow_documentation_creates_markdown_and_references_sections(
        self,
    ) -> None:
        wf = _build_simple_workflow()

        with tempfile.TemporaryDirectory() as tmpdir:
            md_path = os.path.join(tmpdir, "wf.md")
            diagram_path = os.path.join(tmpdir, "wf.png")

            generate_workflow_documentation(
                workflow=wf,
                md_output_path=md_path,
                diagram_output_path=diagram_path,
            )

            self.assertTrue(os.path.exists(md_path))

            with open(md_path, encoding="utf-8") as f:
                content = f.read()

            self.assertIn("# 🕹️ Workflow:", content)
            self.assertIn("⚙️ Workflow Configuration", content)
            self.assertIn("📝 Workflow Input", content)
            self.assertIn("# 👾 Nodes:", content)
            self.assertIn("Node 1# - A-test", content)
            self.assertIn("Node 2# - B-test", content)

    def test_missing_diagrams_keeps_markdown_without_linking_a_stale_image(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            md_path = Path(tmpdir) / "wf.md"
            diagram_path = Path(tmpdir) / "wf.png"
            diagram_path.touch()

            with patch(DIAGRAM_IMPORT, side_effect=ModuleNotFoundError("diagrams")):
                generate_workflow_documentation(
                    _build_simple_workflow(), str(md_path), str(diagram_path)
                )

            self.assertNotIn("![Nodes Diagram]", md_path.read_text(encoding="utf-8"))
            self.assertTrue(diagram_path.exists())

    def test_graphviz_failure_keeps_markdown_without_image_link(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            md_path = Path(tmpdir) / "wf.md"
            diagrams = MagicMock()
            diagrams.Diagram.return_value.__exit__.side_effect = FileNotFoundError(
                "dot"
            )

            with patch(DIAGRAM_IMPORT, side_effect=[diagrams, MagicMock()]):
                generate_workflow_documentation(
                    _build_simple_workflow(), str(md_path), str(Path(tmpdir) / "wf.png")
                )

            self.assertNotIn("![Nodes Diagram]", md_path.read_text(encoding="utf-8"))

    def test_successful_diagram_links_to_actual_relative_filename(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            md_path = Path(tmpdir) / "wf.md"
            diagram = Path(tmpdir) / "my graph"
            diagrams = MagicMock()

            def finish_render(*_args: object) -> None:
                diagram.with_suffix(".png").touch()

            diagrams.Diagram.return_value.__exit__.side_effect = finish_render
            with patch(DIAGRAM_IMPORT, side_effect=[diagrams, MagicMock()]):
                generate_workflow_documentation(
                    _build_simple_workflow(), str(md_path), str(diagram)
                )

            self.assertTrue(diagram.with_suffix(".png").exists())
            self.assertIn(
                "![Nodes Diagram](<my graph.png>)", md_path.read_text(encoding="utf-8")
            )
