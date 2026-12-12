import unittest

from fluxly.node import Node, NodeExecution, NodeOutput
from fluxly.status import StatusCodes
from fluxly.workflow import Workflow, WorkflowInput


class ProducerOutput(NodeOutput):
    value: str = ""


class ProducerExecution(NodeExecution):
    output: ProducerOutput = ProducerOutput()


class Producer(Node):
    produced_value: str = "alpha"

    def _create_execution(self) -> ProducerExecution:
        return ProducerExecution()

    def _logic(self) -> None:
        self.current_execution.output.value = self.produced_value


class ConsumerOutput(NodeOutput):
    seen: str = ""


class ConsumerExecution(NodeExecution):
    output: ConsumerOutput = ConsumerOutput()


class Consumer(Node):
    producer_node: Producer | None = None

    def _create_execution(self) -> ConsumerExecution:
        return ConsumerExecution()

    def _logic(self) -> None:
        assert self.producer_node is not None, "Producer node must be provided before running Consumer"
        self.current_execution.output.seen = self.producer_node.last_execution.output.value


class Node2NodeCommunicationTest(unittest.TestCase):
    def _wf(self, nodes: list[Node]) -> Workflow:
        wf = Workflow(
            name="n2n",
            description="node to node",
            inputs=WorkflowInput(verbose=False),
        )
        for n in nodes:
            wf.add_node(n)
        return wf

    def test_consumer_reads_actual_producer_execution_value(self) -> None:
        producer = Producer(name="producer", produced_value="from-execution")
        consumer = Consumer(name="consumer", producer_node=producer)

        wf = self._wf([producer, consumer])
        wf.add_edge_if_source_completed(producer, consumer)
        wf.execute()

        self.assertEqual(producer.last_execution.status, StatusCodes.COMPLETED)
        self.assertEqual(consumer.last_execution.status, StatusCodes.COMPLETED)
        self.assertEqual(consumer.last_execution.output.seen, "from-execution")
        self.assertIs(consumer.producer_node, producer)
        consumer.producer_node.last_execution.output.value = "mutated"
        self.assertEqual(producer.last_execution.output.value, "mutated")

    def test_clone_rebinds_source_completed_edge_and_node_field(self) -> None:
        producer = Producer(name="producer", produced_value="cloned")
        consumer = Consumer(name="consumer", producer_node=producer)
        wf = self._wf([producer, consumer])
        wf.add_edge_if_source_completed(producer, consumer)

        cloned = wf.clone()
        nodes = {node.name: node for node in cloned.get_nodes()}
        cloned_producer = nodes["producer"]
        cloned_consumer = nodes["consumer"]
        assert isinstance(cloned_producer, Producer)
        assert isinstance(cloned_consumer, Consumer)
        self.assertIs(cloned_consumer.producer_node, cloned_producer)

        cloned.execute()
        self.assertEqual(cloned_consumer.last_execution.output.seen, "cloned")
        self.assertEqual(producer.attempt, 0)

    def test_clone_rebinds_condition_lambda(self) -> None:
        producer = Producer(name="producer", produced_value="from-lambda")
        consumer = Consumer(name="consumer", producer_node=producer)
        wf = self._wf([producer, consumer])
        wf.add_conditional_edge(
            producer,
            consumer,
            condition=lambda: producer.last_execution.status == StatusCodes.COMPLETED,
        )

        cloned = wf.clone()
        cloned.execute()
        nodes = {node.name: node for node in cloned.get_nodes()}
        cloned_consumer = nodes["consumer"]
        assert isinstance(cloned_consumer, Consumer)
        self.assertEqual(cloned_consumer.last_execution.output.seen, "from-lambda")
        self.assertEqual(producer.attempt, 0)


if __name__ == "__main__":
    unittest.main()


