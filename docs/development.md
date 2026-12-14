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

### 4. Build the documentation

```bash
uv run poe docs-build   # strict build, fails on any warning
uv run poe docs         # local preview server
```

## ✅ Quality gate checklist

- [ ] `uv run poe check` passes.
- [ ] `uv run poe docs-build` passes when the documentation changes.
