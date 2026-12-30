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
uv sync --locked --group dev
```

### 2. Install the Git hooks

```bash
uv run pre-commit install
```

The hooks run hygiene checks, Ruff, pyright, ty, import contracts, version
sync and formatting of both Rust crates. They do not run the full test suite. See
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
It requires lint, typing, the security scan, Python tests and distribution
builds to succeed, and reports failure when a blocking job fails or is skipped.
A known CVE therefore blocks every pull request and release until it is fixed.

On main, `02-tag-sync.yml` runs the same CI before creating a release tag.
It dispatches `03-publish.yml` as a separate run on that tag, with the expected
version and commit SHA. Every 03 run calls 05 to build native updater
distributions, runs the quality gate, validates the version, tag and commit,
and verifies the same-run `dist` artifact before publishing it with OIDC and
PEP 740 attestations. No artifact is reused from a previous workflow run.
Manual dispatch defaults to preview mode. Release docs run after successful
publication; the no-new-version path deploys the `unreleased` docs snapshot.
See the [workflow guide](https://github.com/neuraaak/eztuf/blob/main/.github/workflows/README.md)
for asynchronous dispatch, Trusted Publishing setup and recovery.

### 4. Build the documentation

```bash
uv run poe docs-build   # strict build, fails on any warning
uv run poe docs         # local preview server
```

The [release demo](getting-started.md#3-see-a-release-cycle) and the
[example generator](examples/index.md#build-your-own-example) are generated in
`includes/` from the `eztuf` command and the library defaults. A test fails
while they are out of date. Regenerate them with:

```bash
uv run poe docs-widgets
```

## Rust and test prerequisites

Install rustup to use the exact toolchain in `rust-toolchain.toml`. The
[contributor guide](https://github.com/neuraaak/eztuf/blob/main/CONTRIBUTING.md#rust-updater-checks)
lists the formatting, clippy and test commands for both crates, plus the
native graphics dependencies required to build the GUI.

`poe test-ci` is the only command that enforces the 85% coverage threshold.
Local subsets and docs coverage reports are ungated. Uncategorized tests
default to `unit`; explicit `integration` tests cover real processes and
package/platform integration. Package builds and opt-in desktop checks also
carry `slow`, so `poe test-fast` can exclude them. Deprecation warnings fail
tests. CI audits Python dependencies and both Cargo lockfiles in the separate,
blocking security job. Dependabot updates `uv.lock` and both Cargo locks.

## ✅ Quality gate checklist

- [ ] `uv run poe check` passes.
- [ ] `uv run poe docs-build` passes when the documentation changes.

## Local package inspection and release recovery

Use `uv run poe build` to inspect a local wheel and source archive, then
`uv run twine check dist/*` to validate metadata. The former build/upload
wrapper scripts have been retired. A local build with an empty `bin/` is
not a publishable release: workflow `05` supplies and verifies the native
binaries, and workflow `03` publishes those exact artifacts with OIDC.

To recover an approved release after a failed upload, run:

```sh
gh workflow run 03-publish.yml --repo neuraaak/eztuf --ref vX.Y.Z -f tag_action=create
```

This performs a production upload after the workflow's validation gates.
Use `tag_action=preview` on a branch for build-only validation.

## Distribution contents and native inventories

The wheel bundles Windows x86_64 and Linux x86_64/glibc updater executables.
Other platforms can use the Python APIs and supported legacy installers, but
`get_updater_path()` has no bundled binary for macOS, ARM or musl Linux.

The sdist includes the same prebuilt binaries when present, both Rust crates'
manifests, lockfiles and source directories, the pinned toolchain and the Python
build hook. It deliberately omits test fixtures/keys, CI scripts, development
tracking files and `uv.lock`. Hatchling also retains `.gitignore` for source
rebuild selection. Build a wheel from the sdist with `uv build --wheel`; to
rebuild native executables first, install rustup and the GUI system libraries
listed in CONTRIBUTING, then use:

```sh
cargo build --release --locked --manifest-path src/updater/Cargo.toml
cargo build --release --locked --manifest-path src/updater/gui/Cargo.toml
```

Place the resulting CLI and GUI executables in `bin/<target>/`, alongside their
SHA-256 sidecars, before building the Python wheel. CI performs this assembly
and verifies every supported target before publication. Source builds do not
automatically cross-compile missing platforms.

Every non-editable wheel contains `eztuf-updater.cdx.json` and
`eztuf-updater-gui.cdx.json` in `.dist-info/sboms/` (PEP 770), covered by RECORD.
The build hook deterministically generates CycloneDX 1.6 inventories from both
Cargo locks, including package URLs, registry checksums and dependency edges.
These inventories cover all locked features, development and target-specific
dependencies; they are not a claim that every component is linked into every
binary. A wheel rebuilt from the sdist regenerates the same inventories. The
build hook needs Hatchling 1.33 or later; runtime dependencies are unchanged.
