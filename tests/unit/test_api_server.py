import time
import unittest
from contextlib import ExitStack
from queue import Queue
from threading import Event
from typing import Any, cast

from fastapi import status
from fastapi.testclient import TestClient

from fluxly.core.api.server import ApiConfig, build_app
from fluxly.core.node.node import Node
from fluxly.core.status import StatusCodes
from fluxly.core.workflow.input import WorkflowInput
from fluxly.core.workflow.workflow import Workflow
from fluxly.node import NodeExecution, NodeOutput


class _NoopNode(Node):
    def _logic(self) -> None:
        return None


class _EchoInput(WorkflowInput):
    message: str


class _EchoOutput(NodeOutput):
    message: str = ""


class _EchoExecution(NodeExecution):
    output: _EchoOutput = _EchoOutput()


def _finished_run(client: TestClient, run_id: str) -> dict[str, Any]:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        response = client.get(f"/runs/{run_id}")
        response.raise_for_status()
        run = response.json()
        if run["status"] not in {"WAITING", "IN_PROGRESS"}:
            return run
        time.sleep(0.01)
    raise AssertionError(f"Run {run_id} did not finish")


def _build_simple_workflow() -> Workflow:
    wf = Workflow(
        name="ApiTestWF",
        description="API test workflow",
        version="0.0.1",
        inputs=WorkflowInput(verbose=False, timeout_seconds=5),
    )

    wf.add_node(_NoopNode(name="noop-node", description="No operation"))
    return wf


class TestApiServer(unittest.TestCase):
    def setUp(self) -> None:
        wf = _build_simple_workflow()
        endpoints = {"test": (wf, WorkflowInput)}
        app = build_app(endpoints=endpoints, config=ApiConfig())
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.client = stack.enter_context(TestClient(app))

    def test_health_endpoint(self) -> None:
        res = self.client.get("/health")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.json(), {"status": "ok"})

    def test_submit_run_and_fetch_status(self) -> None:
        res = self.client.post("/test/run", json={})
        self.assertEqual(res.status_code, status.HTTP_202_ACCEPTED)
        data = res.json()
        self.assertIn("run_id", data)
        self.assertEqual(data["endpoint"], "test")
        self.assertIn(data["status"], [s.name for s in StatusCodes])

        run_id = data["run_id"]

        final = _finished_run(self.client, run_id)
        self.assertEqual(final["run_id"], run_id)
        self.assertEqual(final["endpoint"], "test")
        self.assertEqual(final["status"], StatusCodes.COMPLETED.name)

        res4 = self.client.get(f"/test/runs/{run_id}")
        self.assertEqual(res4.status_code, status.HTTP_200_OK)

        res5 = self.client.get(f"/wrong/runs/{run_id}")
        self.assertEqual(res5.status_code, status.HTTP_404_NOT_FOUND)

    def test_submit_validation_error(self) -> None:
        # retry_delay_seconds must be >= 0; negative should 422
        res = self.client.post("/test/run", json={"retry_delay_seconds": -1})
        self.assertEqual(res.status_code, 422)

    def test_empty_workflow_run_is_recorded_as_failed(self) -> None:
        wf = Workflow(name="empty-api", inputs=WorkflowInput(verbose=True))
        with TestClient(
            build_app({"empty": (wf, WorkflowInput)}, ApiConfig())
        ) as client:
            submitted = client.post("/empty/run", json={})
            run = _finished_run(client, submitted.json()["run_id"])
        self.assertEqual(run["status"], StatusCodes.FAILED.name)
        self.assertIsNotNone(run["error"])

    def test_factory_error_is_reported_as_a_failed_run(self) -> None:
        def broken_factory() -> Workflow:
            raise RuntimeError("construction failed")

        with TestClient(
            build_app({"broken": (broken_factory, WorkflowInput)}, ApiConfig())
        ) as client:
            submitted = client.post("/broken/run", json={})
            self.assertEqual(submitted.status_code, 202)
            run = _finished_run(client, submitted.json()["run_id"])
        self.assertEqual(run["status"], StatusCodes.FAILED.name)
        self.assertEqual(run["error"], "construction failed")

    def test_overlapping_factory_runs_keep_their_own_input_and_result(self) -> None:
        started: Queue[str] = Queue()
        finish = Event()
        built: list[Workflow] = []

        class Echo(Node):
            def _create_execution(self) -> _EchoExecution:
                return _EchoExecution()

            def _logic(self) -> None:
                message = cast(_EchoInput, self.workflow_input).message
                started.put(message)
                if not finish.wait(timeout=10):
                    raise TimeoutError("test did not release the node")
                cast(_EchoOutput, self.current_execution.output).message = message

        def build() -> Workflow:
            workflow = Workflow(name="echo")
            workflow.add_node(Echo(name="echo"))
            built.append(workflow)
            return workflow

        with TestClient(
            build_app({"echo": (build, _EchoInput)}, ApiConfig())
        ) as client:
            self.assertEqual(client.post("/echo/run", json={}).status_code, 422)
            self.assertEqual(built, [])
            try:
                run_ids = {
                    message: client.post("/echo/run", json={"message": message}).json()[
                        "run_id"
                    ]
                    for message in ("first", "second")
                }
                self.assertEqual(
                    {started.get(timeout=5), started.get(timeout=5)}, set(run_ids)
                )
                self.assertEqual(len(set(run_ids.values())), 2)
                for run_id in run_ids.values():
                    self.assertEqual(
                        client.get(f"/runs/{run_id}").json()["status"], "IN_PROGRESS"
                    )
            finally:
                finish.set()

            for message, run_id in run_ids.items():
                run = _finished_run(client, run_id)
                self.assertEqual(run["status"], "COMPLETED")
                execution = run["executions"][0]["output"]["node_to_executions"][
                    "echo"
                ][0]
                self.assertEqual(execution["output"]["message"], message)
        self.assertEqual(len({workflow.id for workflow in built}), 2)
        self.assertEqual([workflow.attempt for workflow in built], [1, 1])

    def test_timed_out_node_cannot_change_published_result(self) -> None:
        release_node = Event()
        changed_output = Event()

        class LateOutput(Node):
            def _create_execution(self) -> _EchoExecution:
                return _EchoExecution()

            def _logic(self) -> None:
                if release_node.wait(timeout=5):
                    cast(_EchoOutput, self.current_execution.output).message = "too late"
                    changed_output.set()

        def build() -> Workflow:
            workflow = Workflow(name="late-output")
            workflow.add_node(LateOutput(name="late", timeout_seconds=1))
            return workflow

        with TestClient(build_app({"late": (build, WorkflowInput)}, ApiConfig())) as client:
            submitted = client.post("/late/run", json={})
            run_id = submitted.json()["run_id"]
            try:
                run = _finished_run(client, run_id)
                self.assertEqual(run["status"], StatusCodes.TIMED_OUT.name)
            finally:
                release_node.set()
            self.assertTrue(changed_output.wait(timeout=5))
            self.assertEqual(client.get(f"/runs/{run_id}").json(), run)

    def test_get_nonexistent_run_returns_404(self) -> None:
        res = self.client.get("/runs/does-not-exist")
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)
        res2 = self.client.get("/test/runs/does-not-exist")
        self.assertEqual(res2.status_code, status.HTTP_404_NOT_FOUND)


if __name__ == "__main__":
    unittest.main()
