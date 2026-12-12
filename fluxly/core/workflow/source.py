from collections.abc import Callable, Mapping

from fluxly.core.workflow.input import WorkflowInput
from fluxly.core.workflow.workflow import Workflow

WorkflowSource = Workflow | Callable[[], Workflow]
Endpoint = tuple[WorkflowSource, type[WorkflowInput]]
Endpoints = Mapping[str, Endpoint]


def create_workflow(source: WorkflowSource) -> Workflow:
    if isinstance(source, Workflow):
        return source.clone()

    workflow = source()
    if not isinstance(workflow, Workflow):
        raise TypeError("The workflow factory must return a Workflow")
    return workflow
