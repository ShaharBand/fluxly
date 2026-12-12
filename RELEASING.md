# Release checklist

1. Review the [release notes](release-notes.md). For a release, move the pending categories and bullets into a new `## X.Y.Z (YYYY-MM-DD)` section and leave **Latest Changes** empty. Use `Category: Release` with an empty `Note:` in that PR. Confirm CI passes on Python 3.10–3.14 and the docs build. To try the base wheel locally on Python 3.14, run `pixi run -e ci-py314 wheel-smoke`. See [the workflow](.github/workflows/tests.yml) for the minimum FastAPI and diagrams checks.
2. Verify the candidate from [TestPyPI](https://test.pypi.org/project/fluxly/). In a temporary directory, download the exact candidate with `python -m pip download --only-binary=:all: --no-deps --index-url https://test.pypi.org/simple/ "fluxly==VERSION"`, substituting the candidate version. Install that local wheel in a fresh environment with normal PyPI configured for dependencies. Copy [the quickstart](examples/quickstart.py) and [its smoke test](tests/integration/test_quickstart.py) into the temporary directory, install `pytest`, and run `python -m pytest test_quickstart.py`. For diagram verification, install the extra and check that `dot -V` works before asking Fluxly for an image.
3. Use the existing [deploy workflow](.github/workflows/deploy.yml) with target `pypi` and the intended version bump. Confirm the Git tag, GitHub release, and PyPI wheel all refer to the same version. Use the matching version section from `release-notes.md` for the GitHub release description.
4. Repeat the smoke test against the exact published version on PyPI. In a separate project, follow [Getting Started](docs/getting-started.md) from `pip install fluxly` through the CLI and HTTP runs.

If publishing fails after the tag was pushed, start a new deploy run with `target: pypi` and set `retry_tag` to that tag. It builds the original commit without bumping the version or moving the tag.

For other PRs, fill in `Category:` and `Note:` in the PR description. CI checks the format and adds the note to **Latest Changes** after merge. The workflow token needs permission to update `release-notes.md` on `main`; branch rules can block that write.

## Adoption pilot

After confirming the published quickstart works, invite five developers who already run Python jobs in CI or containers. Share the [quickstart](docs/getting-started.md), which shows the same job from a CLI and via HTTP. Ask participants to start with the guide and note where they get stuck before offering help.

Track three outcomes:

- **Discovery:** Record where participants heard about the demo. When GitHub traffic data is available, review referrers and visits around each share. Keep traffic counts separate from pilot results.
- **First run:** Count how many of the five participants get the documented CLI and HTTP results in under ten minutes without help. Record the first blocker or unclear step for each unsuccessful attempt.
- **Continued use:** Within two weeks, ask each participant whether they tried a second workflow of their own and what stopped them if they didn't. Record nonresponses separately. Stars and downloads don't measure this.

Turn repeated, reproducible blockers into small starter issues with expected behavior and a way to verify the fix. Draft invitation: “Do you run Python jobs in CI or containers? Try one two-step job from the terminal and over HTTP. Where did the guide slow you down, and would you use this for one of your jobs?”
