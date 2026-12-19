# Git Hooks

Local hooks use [pre-commit](https://pre-commit.com/) and the repository's
`.pre-commit-config.yaml`.

## Setup

Install uv and rustup first; `rust-toolchain.toml` selects the exact Rust
compiler, rustfmt and clippy. If `core.hooksPath` points to the legacy `.hooks/`
directory, unset that local Git setting before installing pre-commit.

```sh
uv sync --locked --group dev
uv run pre-commit install
```

This installs `.git/hooks/pre-commit`. It does not install a pre-push hook.

## Checks

- Merge conflict markers and YAML/TOML syntax.
- Ruff formatting and lint fixes.
- Pyright and ty type checks.
- Import-linter layer contracts.
- Version synchronization when `pyproject.toml` changes.
- `cargo fmt --check` for both Rust manifests when updater or toolchain files change.

Hooks are fast local checks. Run `uv run poe check` for Python tests and the
Rust clippy/test commands from [CONTRIBUTING.md](../CONTRIBUTING.md) before
submitting changes to the updater. CI enforces those additional checks.

When a hook changes a file, review the diff, stage the corrected file and
commit again.

## Run manually

```sh
uv run pre-commit run --all-files
uv run pre-commit run pyright --all-files
uv run pre-commit run ty --all-files
uv run pre-commit run cargo-fmt-cli --all-files
uv run pre-commit run cargo-fmt-gui --all-files
```
