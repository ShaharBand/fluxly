# Release Notes

## Latest Changes

## 0.4.1 (2026-12-12)

### Features

* 🐍 Add Python 3.14 support.
* ✨ Accept workflow factories so CLI and HTTP runs can start with fresh nodes. Existing prebuilt workflows still work.
* 🖼️ Make workflow images optional with `fluxly[diagrams]` and Graphviz. Markdown still works with the base installation.

### Fixes

* Build PyPI releases from their Git tags and archive the shipped release notes automatically after publishing. PR [#3](https://github.com/ShaharBand/fluxly/pull/3) by [@ShaharBand](https://github.com/ShaharBand).
* Record merged release notes on pushes to `main` without requiring a `pull_request_target` policy exception. PR [#2](https://github.com/ShaharBand/fluxly/pull/2) by [@ShaharBand](https://github.com/ShaharBand).
* 🐛 Fix API startup on Python 3.10 and HTTP 422 responses on the minimum supported FastAPI version.
* 🐛 Keep literal angle brackets and braces intact in logs and workflow summaries.

### Docs

* 📝 Show how to install Fluxly, pass typed data between two steps, and retrieve the finished workflow after an HTTP 202 response.

### Internal

* ✅ Test clean wheel installs across Python 3.10–3.14 in parallel.
* 👷 Validate categorized release notes in pull requests and add them to this file automatically after merge. PR [#1](https://github.com/ShaharBand/fluxly/pull/1) by [@ShaharBand](https://github.com/ShaharBand).

## 0.3.2 (2026-06-19)

### Fixes

* 🐛 Compute the next PyPI version from the latest Git tag.

## 0.3.1 (2026-06-19)

### Docs

* 📝 Use absolute image URLs so the README renders on PyPI.

## 0.2.1 (2026-06-19)

### Features

* ✨ Add a file-backed ETL example.

### Fixes

* 🐛 Preserve subclass fields when serializing workflow inputs and node outputs.

## 0.1.1 (2026-01-15)

### Features

* ✨ Publish Fluxly with typed workflow inputs and generated CLI and HTTP entrypoints.
