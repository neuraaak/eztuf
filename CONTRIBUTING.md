# Contributing to Eztuf

All contributors must open a **pull request** targeting `main`, including for
documentation changes. Only the repository owner may commit or push directly
to `main`.

## Start a change

1. Check existing issues and pull requests for related work. For a large
   change, discuss the proposed behavior before implementing it.
2. Fork the repository if you need write access. In your clone, create a
   branch from the latest `main` and keep it focused on one change.
3. Install [uv](https://docs.astral.sh/uv/) and run these commands from the
   repository root.

```sh
uv sync --locked --group dev
uv run poe check
```

## Verify your change

Add a regression test for a bug fix. Update examples and documentation when
behavior changes. Run `uv run poe check` again before submitting code and
`uv run poe docs-build` when you change the documentation site.

Edit logos and the favicon in `assets/branding/`. Both `uv run poe docs` and
`uv run poe docs-build` copy them to `docs/assets/branding/` before Zensical
starts. Restart the preview after changing the originals.

### Rust updater checks

Install [rustup](https://rustup.rs/). The repository's `rust-toolchain.toml`
automatically selects the pinned compiler and installs rustfmt and clippy.
From the repository root, run the checks used by `05-build-updater.yml`:

```sh
rustup show active-toolchain
cargo fmt --manifest-path src/updater/Cargo.toml --check
cargo fmt --manifest-path src/updater/gui/Cargo.toml --check
cargo clippy --manifest-path src/updater/Cargo.toml --locked --all-targets -- -D warnings
cargo clippy --manifest-path src/updater/gui/Cargo.toml --locked --all-targets -- -D warnings
cargo test --manifest-path src/updater/Cargo.toml --locked
cargo test --manifest-path src/updater/gui/Cargo.toml --locked
```

On Debian/Ubuntu, the GUI needs `pkg-config`, `libx11-dev`, `libxi-dev`,
`libxcursor-dev`, `libxrandr-dev`, `libxkbcommon-dev`, `libwayland-dev` and
`libgl1-mesa-dev`. Windows builds need the MSVC C++ build tools and Windows SDK.
CI builds the shipped Windows and Linux executables and verifies the package
contents. Dependency audits for both Cargo lockfiles run in the separate
security job; an advisory finding fails `CI result` and blocks the merge.

### Python test selections and coverage

`uv run poe test-unit` selects isolated tests; tests without an explicit
category default to `unit` via `tests/conftest.py`. Use
`uv run pytest -m integration` for process/platform/build tests and
`uv run pytest -m slow --collect-only` to list slow package/GUI checks.
`uv run poe test-fast` excludes `slow` tests. GUI end-to-end testing requires
`EZTUF_GUI_E2E_BINARY` and a graphical desktop; native wheel smoke tests require
the distribution artifact. Those requirements are reported as skips locally.

Only `uv run poe test-ci` enforces the 85% coverage threshold. Ordinary local
subsets and documentation reports collect coverage without that gate.
Deprecation warnings fail the test suite. `poe check` combines formatting,
lint, pyright, ty, import contracts and the full local Python test suite.
Pre-commit runs fast checks, including pyright and Rust formatting; it does
not replace the Python tests or Rust clippy/tests.

## Open a pull request

Use English and [Conventional Commits](https://www.conventionalcommits.org/)
for commit messages. Push your branch and open a pull request against `main`.
Include the following so reviewers can reproduce your results.

- The problem, the proposed change and any related issue.
- Steps to verify the behavior, including the expected result.
- Checks you ran, their results and any checks you skipped with the reason.

Follow [SECURITY.md](SECURITY.md) for private vulnerability reports. Remove
credentials and personal data from logs and examples before sharing them.
