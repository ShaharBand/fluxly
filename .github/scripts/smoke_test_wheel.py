import argparse
import os
import shutil
import subprocess
import venv
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
SMOKE_FILES = (
    ROOT / "examples/quickstart.py",
    ROOT / "tests/integration/test_quickstart.py",
    ROOT / ".github/scripts/wheel_checks.py",
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Install and test a freshly built wheel."
    )
    parser.add_argument("--with", dest="requirements", action="append", default=[])
    parser.add_argument("tests", nargs="*")
    args = parser.parse_args()
    tests = args.tests or ["test_quickstart.py", "wheel_checks.py::test_base_install"]

    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    with TemporaryDirectory(prefix="fluxly-wheel-") as temp:
        directory = Path(temp)
        dist = directory / "dist"
        subprocess.run(
            ["hatch", "build", "-t", "wheel", str(dist)], cwd=ROOT, check=True
        )
        (wheel,) = dist.glob("fluxly-*.whl")
        for source in SMOKE_FILES:
            shutil.copy2(source, directory)

        environment = directory / ".venv"
        venv.create(environment, with_pip=True)
        python = environment / (
            "Scripts/python.exe" if os.name == "nt" else "bin/python"
        )
        subprocess.run(
            [
                python,
                "-m",
                "pip",
                "install",
                wheel,
                "pytest>=8.4.2,<9",
                *args.requirements,
            ],
            cwd=directory,
            env=env,
            check=True,
        )
        subprocess.run(
            [python, "-m", "pytest", "-q", *tests], cwd=directory, env=env, check=True
        )


if __name__ == "__main__":
    main()
