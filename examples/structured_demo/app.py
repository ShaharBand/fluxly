from examples.structured_demo.workflow.builder import build_demo_workflow
from examples.structured_demo.workflow.input import DemoWorkflowInput
from fluxly import Fluxly


def main() -> None:
    cli = Fluxly()
    cli.add_endpoint("structured-demo", build_demo_workflow, DemoWorkflowInput)
    cli.run()


if __name__ == "__main__":
    main()
