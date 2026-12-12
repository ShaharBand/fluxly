import time
import unittest

from loguru import logger

from fluxly.exceptions import (
    DataErrorException,
    TimeoutException,
)
from fluxly.node import Node
from fluxly.status import StatusCodes
from fluxly.workflow import NodesNotFoundException, Workflow, WorkflowInput


class OkNode(Node):
    def _logic(self) -> None:
        pass


class FailNode(Node):
    def _logic(self) -> None:
        raise DataErrorException("failure")


class SlowNode(Node):
    def _logic(self) -> None:
        time.sleep((self.timeout_seconds or 1) + 1)


class WorkflowBehaviorTest(unittest.TestCase):
    def _wf(self, node: Node, timeout_seconds: int | None = None) -> Workflow:
        inputs = WorkflowInput(verbose=False, timeout_seconds=timeout_seconds)
        wf = Workflow(
            name="test-workflow",
            description="test workflow",
            version="1.0",
            inputs=inputs
        )
        wf.add_node(node)
        return wf

    def test_success(self) -> None:
        wf = self._wf(OkNode(name="ok-node"))
        wf.execute()
        self.assertEqual(wf.last_execution.status, StatusCodes.COMPLETED)

    def test_retry_then_success(self) -> None:
        class Flaky(Node):
            fail_times: int = 1
            def _logic(self) -> None:
                if self.attempt <= self.fail_times:
                    raise DataErrorException("transient")

        node = Flaky(name="flaky", max_retries=2, retry_delay_seconds=0)
        wf = self._wf(node)
        wf.execute()
        self.assertEqual(node.attempt, 2)
        self.assertEqual(wf.last_execution.status, StatusCodes.COMPLETED)

    def test_failure_sets_status_and_raises(self) -> None:
        wf = self._wf(FailNode(name="fail"))
        with self.assertRaises(DataErrorException):
            wf.execute()
        self.assertEqual(wf.last_execution.status, StatusCodes.DATA_ERROR)

    def test_timeout_sets_status_and_raises(self) -> None:
        node = SlowNode(name="slow", timeout_seconds=1)
        wf = self._wf(node, timeout_seconds=1)
        with self.assertRaises(TimeoutException):
            wf.execute()
        self.assertEqual(wf.last_execution.status, StatusCodes.TIMED_OUT)

    def test_empty_workflow_raises_nodes_not_found(self) -> None:
        wf = Workflow(name="empty-wf", inputs=WorkflowInput(verbose=True))
        with self.assertRaises(NodesNotFoundException):
            wf.execute()

    def test_timeout_late_write_stays_on_timed_out_attempt(self) -> None:
        late_attempts: list[tuple[int, int]] = []

        class LateWrite(Node):
            def _logic(self) -> None:
                started = self.current_execution.attempt
                time.sleep(1.3)
                late_attempts.append((started, self.current_execution.attempt))

        node = LateWrite(name="late-write", timeout_seconds=1, max_retries=2, retry_delay_seconds=0)
        wf = self._wf(node, timeout_seconds=5)
        with self.assertRaises(TimeoutException):
            wf.execute()
        time.sleep(0.6)
        self.assertIn((1, 1), late_attempts)
        self.assertNotIn((1, 2), late_attempts)

    def test_workflow_timeout_does_not_start_downstream_node(self) -> None:
        class Slow(Node):
            def _logic(self) -> None:
                time.sleep(1.2)

        class Child(Node):
            def _logic(self) -> None:
                pass

        slow = Slow(name="slow-parent")
        child = Child(name="child-node")
        wf = Workflow(
            name="timeout-wf",
            description="timeout downstream",
            version="1.0",
            inputs=WorkflowInput(verbose=False, timeout_seconds=1),
        )
        wf.add_node(slow)
        wf.add_node(child)
        wf.add_edge(slow, child)
        with self.assertRaises(TimeoutException):
            wf.execute()
        time.sleep(0.6)
        self.assertEqual(child.attempt, 0)

    def test_workflow_init_keeps_foreign_loguru_sink(self) -> None:
        messages: list[str] = []

        def sink(message: object) -> None:
            messages.append(str(message))

        sink_id = logger.add(sink)
        try:
            Workflow(name="log-wf", inputs=WorkflowInput(verbose=False))
            logger.info("still-there")
        finally:
            logger.remove(sink_id)
        self.assertTrue(any("still-there" in message for message in messages))


if __name__ == "__main__":
    unittest.main()


