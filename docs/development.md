# Development

Set up a local environment to change eztuf and validate the change. The rules
for pull requests are in
[CONTRIBUTING.md](https://github.com/neuraaak/eztuf/blob/main/CONTRIBUTING.md).

## 🔧 Prerequisites

- Python 3.13 or later
- Git
- [uv](https://docs.astral.sh/uv/)

## 📝 Steps

### 1. Install the dependencies

```bash
git clone https://github.com/neuraaak/eztuf.git
cd eztuf
uv sync --group dev
```

### 2. Install the Git hooks

```bash
uv run pre-commit install
```

The hooks run ruff, ty and the version sync on each commit. See
[`.hooks/hooks-usage.md`](https://github.com/neuraaak/eztuf/blob/main/.hooks/hooks-usage.md).

### 3. Run the quality gate

```bash
uv run poe check
```

It runs, in order: format check, lint, type check (pyright then ty), import
contracts (import-linter, see [Architecture](architecture.md)) and tests.

On pull requests, `01-ci.yml` also calls the reusable `05-build-updater.yml`
workflow. It checks and builds the Windows and Linux Rust binaries, assembles
the wheel and source archive, and verifies their embedded resources. Its `dist`
artifact contains the distributions that passed these checks.

Set **CI result** as a required status check in the repository's GitHub rules.
It requires lint, typing, Python tests and distribution builds to succeed, and
reports failure when a blocking job fails or is skipped. Security scanning
remains separate from this required check.

On main, `02-tag-sync.yml` runs the same CI before creating a release tag.
`03-publish.yml` then validates the version and tag and publishes the existing
`dist` artifact from that run, without rebuilding. It does not reuse artifacts
from an earlier pull request run. A standalone call or manual dispatch of 03
builds through 05 and runs the quality gate before any publication; manual
dispatch defaults to preview mode.

### 4. Build the documentation

```bash
uv run poe docs-build   # strict build, fails on any warning
uv run poe docs         # local preview server
```

## ✅ Quality gate checklist

- [ ] `uv run poe check` passes.
- [ ] `uv run poe docs-build` passes when the documentation changes.
