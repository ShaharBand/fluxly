from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fluxly.core.api.models import RunRecord
from fluxly.core.status import StatusCodes
from fluxly.core.workflow.input import WorkflowInput
from fluxly.core.workflow.models import EndpointType
from fluxly.core.workflow.source import WorkflowSource, create_workflow
from fluxly.core.workflow.workflow import Workflow


class RunnerService:
    """Keep the HTTP run registry on the application's event loop."""

    def __init__(self) -> None:
        self._runs: dict[str, dict[str, Any]] = {}
        self._tasks: set[asyncio.Task[None]] = set()

    def submit(
        self, endpoint: str, source: WorkflowSource, inputs: WorkflowInput
    ) -> dict[str, Any]:
        run_id = str(uuid4())
        template = source if isinstance(source, Workflow) else None
        record = RunRecord(
            run_id=run_id,
            endpoint=endpoint,
            workflow_name=template.name if template else None,
            workflow_version=template.version if template else None,
            submitted_at=datetime.now(timezone.utc).isoformat(),
            status=StatusCodes.WAITING.name,
        ).model_dump(mode="json")
        self._runs[run_id] = record
        task = asyncio.create_task(self._run(run_id, endpoint, source, inputs))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return record

    async def _run(
        self, run_id: str, endpoint: str, source: WorkflowSource, inputs: WorkflowInput
    ) -> None:
        record = self._runs[run_id]
        record.update(
            status=StatusCodes.IN_PROGRESS.name,
            started_at=datetime.now(timezone.utc).isoformat(),
        )
        try:
            workflow = await asyncio.to_thread(create_workflow, source)
            workflow.inputs = inputs
            workflow.assign_run_id(run_id)
            workflow.assign_trigger(
                endpoint_type=EndpointType.API, endpoint_name=endpoint
            )
            record.update(
                workflow_name=workflow.name,
                workflow_version=workflow.version,
                workflow_id=workflow.id,
            )
            record.update(await asyncio.to_thread(_execute, workflow))
        except Exception as error:
            record.update(status=StatusCodes.FAILED.name, error=str(error))

    def get(self, run_id: str) -> dict[str, Any] | None:
        return self._runs.get(run_id)


def _execute(workflow: Workflow) -> dict[str, Any]:
    error = None
    try:
        workflow.execute()
    except Exception as exception:
        error = str(exception)

    latest = (
        workflow.executions[-1].status if workflow.executions else StatusCodes.FAILED
    )
    if error is not None and latest == StatusCodes.COMPLETED:
        latest = StatusCodes.FAILED
    # Publish data, not live executions that a timed-out node could still change.
    return {
        "status": latest.name,
        "executions": [
            execution.model_dump(mode="json") for execution in workflow.executions
        ],
        "error": error,
    }
