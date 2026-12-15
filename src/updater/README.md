# Rust updater foundation

This experimental component starts the standalone, cross-platform installer for
Eztuf. It is isolated from `src/eztuf`: Python does not import it, compile it,
or launch it. Existing Python installers, including robocopy on Windows, retain
their current behavior. No Rust executable is bundled with the Python package.

## Layout and responsibilities

- `src/lib.rs`: GUI-independent installation plan, progress callbacks, backup
  and rollback on returned errors. No runtime crate dependencies.
- `src/main.rs`: a small CLI to exercise the engine independently of Python.
- `tests/`: filesystem and CLI tests, including injected failures and rollback.
- `gui/`: optional egui desktop prototype, with its own build and lockfile. See
  [GUI preview](gui/README.md) for light/dark/system themes and accent options.

The library and CLI share one Cargo package; the GUI is a separate package.
The GUI currently simulates updates. Its future integration can consume
`InstallPlan` and its progress callbacks without importing Python or duplicating
the installation engine. Rust components have their own experimental version;
this PR does not change the Python package's version.

The intended boundary is:

```text
Python / python-tuf                 Standalone Rust process
------------------                 -----------------------
verify signed metadata
 download and verify targets
 reconstruct patches and extract
                              -->  wait for application shutdown (future)
                                   install verified, extracted files
                                   display progress in GUI (future)
                                   restore originals on installation error
                                   restart application (future)
```

Rust does not download files or reimplement TUF. The application must keep the
verified staging directory private and unchanged until installation finishes.
The executable itself will need to be distributed through a trusted channel,
for example shipped with the application.

## Build and validate

Requires Rust 1.85+ (edition 2024). Run from the repository root:

```sh
cargo fmt --manifest-path src/updater/Cargo.toml --check
cargo clippy --manifest-path src/updater/Cargo.toml --locked --all-targets -- -D warnings
cargo test --manifest-path src/updater/Cargo.toml --locked
cargo build --manifest-path src/updater/Cargo.toml --locked --release
```

The binary is `src/updater/target/release/eztuf-updater` (`.exe` on Windows). Build
separately for each OS and CPU architecture; Rust does not make one universal
binary for all platforms. Only Linux has been executed locally for this initial
PR. `cargo check --all-targets` also passes for Windows x86_64 GNU and macOS
ARM64; these are compile checks, not native execution or linked builds. Native
Windows and macOS validation is still required. CI integration is deferred.

## Try it on disposable directories

Both the source and destination directories must already exist. By default,
the CLI validates the directory trees and prints the number of files to copy
without changing either tree:

```sh
cargo run --manifest-path src/updater/Cargo.toml -- /path/to/verified-staging /path/to/disposable-app
```

To install, stop the application first, then provide an explicit flag and a
backup path that does not exist. Its parent must exist on the destination's
filesystem, because originals are moved into backup with filesystem renames:

```sh
cargo run --manifest-path src/updater/Cargo.toml -- /path/to/verified-staging /path/to/disposable-app --apply --backup /path/to/new-backup
```

Paths with spaces must be quoted in the invoking shell. The CLI accepts OS-native
paths without requiring UTF-8. Invalid arguments or installation errors return a
nonzero exit code. This CLI is a development entry point, not yet a replacement
for the Python install hook.

## Current behavior and limits

- Source and destination must not overlap. The new backup directory must be
  separate from both. Planning performs no writes and checks type conflicts.
- Installation overlays regular files, creates missing directories, preserves
  file permissions (including Unix executable bits), and retains unrelated
  destination files. It does not purge files missing from the new version.
- Symbolic links and special files inside the source, or at affected destination
  paths, are rejected. In particular, macOS bundles containing symlinks are not
  supported yet. This is not a general-purpose directory synchronizer.
- Originals are moved into backup before replacement. New files and directories
  are recorded in an in-memory undo journal. An I/O error or callback cancellation
  triggers rollback in reverse order. Remaining rollback operations are attempted
  even if one fails; `InstallError.rollback_errors` reports incomplete recovery.
- Backups use `originals/` for replaced files and `discarded/` for files moved out
  of the destination during rollback. Read-only files are renamed without
  relaxing their permissions. Both namespaces mirror the relative source paths.
- Backups are retained after success or failure for inspection/recovery. The
  source tree is not consumed. Cleanup is the caller's responsibility.
- Rollback covers returned errors, not crashes, forced termination, panics or
  power loss. There is no persistent journal, directory lock or protection against
  concurrent changes. The caller must exclusively control the involved trees.
- The optional GUI is demo-only. Process waiting, restart, privilege elevation
  and automatic fallback are not implemented yet. In particular, do not launch
  the installer CLI against a running application.

## Next increments

1. Add native process-lifetime handling and a durable recovery journal, then
   exercise installation and failures on Windows, macOS and Linux.
2. Connect the optional egui prototype to real progress events, keeping it outside
   the engine.
3. Define a versioned process protocol for Python, including status and recovery
   results, and opt-in backend selection. Robocopy can remain the Windows
   fallback; use it only before mutation or after confirmed complete rollback.
4. Package/sign platform binaries and define OS-specific handling for bundles,
   links, permissions and restart. OS package-manager installations need their
   own integration and must not be overwritten blindly.
