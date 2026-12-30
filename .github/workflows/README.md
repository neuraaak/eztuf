# CI/CD Pipeline

Numbered workflows each own one responsibility. `03` is a directly dispatched
workflow, not a reusable workflow: it is the only OIDC upload implementation.

```text
00-install-deps  <- dependency cache primer
01-ci            <- lint / types / security / OS × Python tests
02-tag-sync      <- CI -> tag decision -> dispatch 03 (separate run)
03-publish       <- call 05 -> validate -> optional upload -> call 04
05-build-updater <- native updater binaries -> verified wheel and sdist
04-docs          <- versioned / unreleased / preview docs
06-macos         <- macOS tests on PRs, informative, outside the release chain
07-weekly-audit  <- Monday security scan of main, even without changes
```

**CI result** (in `01`) is the only status check to require in the branch
rules. It fails if a blocking job fails, is cancelled or is skipped. `Security
scan` is part of it: a known CVE blocks every PR and release until it is
fixed. Only the macOS tests are left out.

## Modes

| Mode | 02 | 03 | 04 |
| --- | --- | --- | --- |
| create | CI, create immutable version tag, dispatch 03 on that tag | Verify tag/commit, quality gate, build, OIDC upload | Version + latest, only after successful upload |
| skip | Version tag exists; call 04 directly | Not dispatched | Unreleased snapshot |
| preview | Off-main dispatch; CI, no tag, dispatch 03 on source ref | Quality gate and build; no upload | Build only, no push |

`03` also supports direct manual dispatch with `create` or `preview` (default).
The optional `version` and `expected_sha` inputs let `02` assert that the run
uses the version and commit it validated. If the source branch moves before
GitHub creates a preview run, validation fails instead of building other code.
Every dispatch runs `poe check`, including automated dispatches: an input
claiming CI already passed cannot bypass the gate.

## Separate workflow runs

A tag pushed by `GITHUB_TOKEN` does not trigger a tag-push workflow.
`workflow_dispatch` is an exception to that loop protection: `02` uses its
built-in, temporary `GITHUB_TOKEN` with job-scoped `actions: write` to dispatch
`03`. No PAT or repository token secret is needed.

Dispatch is asynchronous. A green `02` on create/preview means CI passed and
GitHub accepted the dispatch, not that publication succeeded. Inspect **03 ·
Publish** on the dispatched ref for build, upload and downstream docs results.
`02` does not wait or deploy release/preview docs; `03` owns that ordering.

## Recovery and immutable tags

Version `pyproject.toml` is unchanged by CI. `vX.Y.Z` is created once and never
moved; only the floating `vX-latest` alias moves on release.
A rerun of `02` after tag creation takes the `skip` path even if upload failed.
Recover by running **03 · Publish** from **tag `vX.Y.Z`**, with `tag_action=create`.
The workflow rejects release mode from a branch, a version mismatch or a
commit different from the tag's commit. `skip-existing` supports partial-upload
recovery. Release docs run only after successful upload; rerunning recovery
also retries docs if publication had already completed.

GitHub executes the workflow definition stored at the selected ref. Old tags
retain their old pipeline; this architecture applies to tags containing this
change. Never move an old release tag to retrofit its workflow.

The local build and token-upload wrapper scripts have been retired. For local
package inspection use `uv run poe build` and `uv run twine check dist/*`.
A local build without the native binaries is not a release artifact; only
`05-build-updater.yml` assembles and verifies the supported binary set.
Production publishing always uses the gated OIDC workflow, including recovery:

```sh
gh workflow run 03-publish.yml --repo neuraaak/eztuf --ref vX.Y.Z -f tag_action=create
```

This command publishes to PyPI; use it only to recover an approved release.
For build-only validation, dispatch `03` with `tag_action=preview` instead.

## Trusted Publishing and attestations

The sole publisher for new releases and recovery is:

| Owner | Repository | Workflow | Environment |
| --- | --- | --- | --- |
| neuraaak | eztuf | `03-publish.yml` | `pypi` |

The public PyPI provenance for both 0.4.0 distributions confirms this publisher
and includes PEP 740 attestations (checked 2026-12-19).

Keep this publisher registered in PyPI. The publisher for `02-tag-sync.yml`
is unused by the new pipeline; retain it if recovery of older releases still
requires the older workflow. This change does not edit registry settings.
The GitHub `pypi` environment must allow version tags (and its reviewer rules
still apply). `id-token: write` is confined to the upload job, which explicitly
enables PEP 740 attestations. No `secrets: inherit` or PyPI token is needed.
Check wheel and sdist provenance on PyPI and verify downloaded files with
`pypi-attestations verify pypi <distribution-file>`. Preview does not exercise
registry acceptance, and `skip-existing` does not add attestations retroactively.

## Local checks

```sh
uv run --frozen --no-build poe check
uv run --frozen --no-build twine check dist/*
uv run --frozen --no-build poe docs-build
```

Tag creation, dispatch, PyPI upload and docs deployment are remote operations.

## Native updater distributions

Every `03` run calls `05-build-updater.yml` to check and build the Windows and
Linux Rust updater binaries, assemble the wheel and sdist, and verify embedded
resources. Validation checks the version/tag/commit, runs `poe check`, downloads
the `dist` artifact from the same run and verifies metadata and native contents.
The upload job publishes those same distributions without rebuilding them.
No cross-run artifact reuse or caller-controlled quality-gate bypass is used.
`01` still calls `05` as a required pre-merge/release check, so the separate
publication run deliberately repeats the native build.

`01` calls `05` with `cargo-cache: true` to reuse the compiled Rust
dependencies. The cache key covers the runner, the target, `rust-toolchain.toml`
and both Cargo lockfiles, so the first run after one of them changes is slower.
`03` leaves the input at its default, `false`: published binaries are always
compiled without that cache.

## Dependency maintenance and local hooks

Dependabot updates the Python `uv.lock`, GitHub Actions, and both Cargo
lockfiles weekly. Cargo updates are grouped per crate. The native build and
security jobs use the compiler and components pinned in `rust-toolchain.toml`;
update that file deliberately when upgrading the build toolchain.

The security job runs cargo-audit 0.23.0 on each Rust lockfile and the existing
Python scan. Each scan still runs if another scan fails. A finding
fails the security job and the required `CI result`, so it blocks merges and
releases. No advisory is suppressed. `01` and `07` cache the cargo-audit
binary: when changing its version, update the install command and the cache key.

Read-only checkouts do not persist credentials. Tag creation retains them,
and the docs job retains them only for create/skip, never preview.
Pre-commit runs pyright, ty and Rust formatting alongside existing fast
checks; Python tests and Rust clippy/tests run in CI. The 85% coverage gate
lives only in `poe test-ci`; local test subsets and docs reports are ungated.

## Zensical documentation

Zensical reads the existing `mkdocs.yml`. Search and section
indexes are built in; mkdocstrings renders the API. `poe docs-coverage`
generates `docs/coverage/report/`, embedded by coverage.md. The git-sourced
Zensical fork of mike is locked in the separate `deploy` group and installed
only by the docs deployment job (without `--no-build`). The cache primer
excludes that group; later mike commands use `--no-sync`. PR builds and all
create/skip/preview semantics stay the same.

The `skip` path publishes the current `main` documentation as `unreleased`.
It replaces that snapshot on every deployment; numbered releases and `latest`
are preserved. After a successful deployment it removes the legacy `dev`
version from mike, so the selector has only one unreleased entry. This cleanup
is idempotent and never runs on `preview`.
