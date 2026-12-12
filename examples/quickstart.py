"""Clean three sample contacts and report the counts through CLI or HTTP."""

import os
from typing import Annotated, cast

from pydantic import Field

from fluxly import Fluxly
from fluxly.api import ApiConfig
from fluxly.node import Node, NodeExecution, NodeOutput
from fluxly.workflow import Workflow, WorkflowInput

CONTACTS = (
    ("Ada", " Ada@Example.com "),
    ("Grace", "not-an-email"),
    ("Lin", " Lin@Example.com "),
)


class ContactInput(WorkflowInput):
    min_name_length: Annotated[
        int, Field(ge=1, description="Minimum length of a contact's name")
    ] = 1
    fail_report: Annotated[
        bool, Field(description="Demonstrate a failing report node")
    ] = False


class CleanedContacts(NodeOutput):
    accepted: list[str] = Field(default_factory=list)
    rejected: list[str] = Field(default_factory=list)


class CleanExecution(NodeExecution):
    output: CleanedContacts = Field(default_factory=CleanedContacts)


class CleanContacts(Node):
    def _create_execution(self) -> CleanExecution:
        return CleanExecution()

    def _logic(self) -> None:
        inputs = cast(ContactInput, self.workflow_input)
        cleaned = cast(CleanedContacts, self.current_execution.output)
        for raw_name, raw_email in CONTACTS:
            name, email = raw_name.strip(), raw_email.strip().lower()
            local, _, domain = email.partition("@")
            if len(name) >= inputs.min_name_length and local and domain:
                cleaned.accepted.append(f"{name} <{email}>")
            else:
                cleaned.rejected.append(name)


class ContactReport(NodeOutput):
    accepted_count: int = 0
    rejected_count: int = 0


class ReportExecution(NodeExecution):
    output: ContactReport = Field(default_factory=ContactReport)


class ReportContacts(Node):
    cleaner: CleanContacts

    def _create_execution(self) -> ReportExecution:
        return ReportExecution()

    def _logic(self) -> None:
        inputs = cast(ContactInput, self.workflow_input)
        if inputs.fail_report:
            raise RuntimeError("contact report failed on purpose")
        # Read the producer's output for this workflow run.
        cleaned = cast(CleanedContacts, self.cleaner.last_execution.output)
        report = cast(ContactReport, self.current_execution.output)
        report.accepted_count = len(cleaned.accepted)
        report.rejected_count = len(cleaned.rejected)
        print(f"{report.accepted_count} accepted, {report.rejected_count} rejected")


def build_workflow() -> Workflow:
    workflow = Workflow(name="contact-cleanup")
    cleaner = CleanContacts(name="clean")
    report = ReportContacts(name="report", cleaner=cleaner)
    workflow.add_node(cleaner)
    workflow.add_node(report)
    workflow.add_edge_if_source_completed(cleaner, report)
    return workflow


def main() -> None:
    app = Fluxly()
    app.add_endpoint("contacts", build_workflow, ContactInput)
    app.configure_api(
        ApiConfig(
            port=int(os.getenv("QUICKSTART_PORT", "8000")),
        )
    )
    app.run()


if __name__ == "__main__":
    main()
