# Rust updater foundation

The standalone Rust installer is stable on Windows and Linux. Release packages
carry its executables as resources; the Python client launches the optional GUI
with `download_and_apply_update(gui=True)`. Existing Python installers, including
robocopy on Windows, remain available. Python verifies and extracts updates
before handing installation to the standalone process.

The maintainer manually validated Windows operation with eztuf 0.4. A fresh
Windows test on the 1.0 release branch is planned during review.

## Layout and responsibilities

- `src/lib.rs`: GUI-independent installation plan, progress callbacks, backup
  and rollback on returned errors. No runtime crate dependencies.
- `src/main.rs`: a small CLI to exercise the engine independently of Python.
- `tests/`: filesystem and CLI tests, including injected failures and rollback.
- `gui/`: optional egui desktop installer, with its own build and lockfile. See
  [GUI installer](gui/README.md) for light/dark/system themes and accent options.

The library and CLI share one Cargo package; the GUI is a separate package.
The GUI uses real progress through the installation library and retains a
separate demo mode. Both interfaces consume
`InstallPlan` and its progress callbacks without importing Python or duplicating
the installation engine. Rust components retain their own Cargo package version,
independent of the Python package's release version.

The intended boundary is:

```text
Python / python-tuf                 Standalone Rust process
------------------                 -----------------------
verify signed metadata
 download and verify targets
 reconstruct patches and extract
                              -->  wait for application shutdown
                                   install verified, extracted files
                                   display real progress in GUI
                                   restore originals on installation error
                                   restart the application automatically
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
binary for all platforms. The reusable build workflow checks and builds Windows
x86_64 MSVC and Linux x86_64 GNU binaries as described below. macOS ARM64 has
only had a compile check, not a linked build or native execution.

## Collect release binaries locally

Run the same script on Windows and Linux with Python 3.10+ and Rust installed:

```sh
python .scripts/build/build_updater.py
```

It builds both the CLI and the GUI with `--locked --release`, using the Rust
compiler's host target. Outputs and SHA-256 sidecars go to
`bin/<target>/`, for example:

```text
bin/x86_64-pc-windows-msvc/eztuf-updater.exe
bin/x86_64-pc-windows-msvc/eztuf-updater-gui.exe
bin/x86_64-unknown-linux-gnu/eztuf-updater
bin/x86_64-unknown-linux-gnu/eztuf-updater-gui
```

Use `--component cli` or `--component gui` to build just one component. Cargo
intermediates are kept in `build/updater/`. Both output directories are ignored
by Git. Existing outputs are replaced for the selected components only after
all selected Cargo builds succeed. Outputs from earlier runs remain if a build
fails; check the script's exit status before distributing artifacts.

`--target <triple>` selects another Rust target, but does not install its
standard library, linker, sysroot or native graphics dependencies. A Windows
compiler alone cannot link a Linux GUI. For local Linux builds from Windows,
run the script inside a Linux environment such as WSL, with Linux Rust and
Python installed. On Debian/Ubuntu, the GUI build prerequisites include:

```sh
sudo apt-get install build-essential pkg-config libx11-dev libxi-dev libxcursor-dev libxrandr-dev libxkbcommon-dev libwayland-dev libgl1-mesa-dev
python3 .scripts/build/build_updater.py
```

Linux executables still require compatible system libraries on the destination
machine. Build on the oldest supported Linux distribution and test on the
intended systems; these are not fully static binaries.

The reusable `05-build-updater.yml` workflow builds x86_64 Windows and Linux
executables on native Windows and Ubuntu 22.04 runners. It is called by
`01-ci.yml` for pull requests and the main release gate, and collects the
executables into `bin/` before building
the wheel and source distribution. Both archives include all targets; the wheel
installs them under `eztuf/bin/<target>/`, allowing an application built on Linux
to bundle the Windows executable. The binaries are resources, not Python native
extensions; the wheel remains installable across platforms.

Only `bin/.gitignore` is tracked. Hatchling explicitly includes generated binary
resources despite Git exclusions and excludes the placeholder. The release gate
checks both archives for the four executables, SHA-256 sidecars and Linux
executable permissions. Local Python builds include whichever targets have been
generated; release verification rejects incomplete packages. The source archive
also carries the binaries so rebuilding a wheel from it retains them.

The publication workflow reuses the verified distributions from the same run;
it does not rebuild them. Standalone publication runs invoke 05 themselves.

Use `from eztuf import get_updater_path` to locate an installed resource. Omit
`target` to detect the current host, or pass `target="x86_64-pc-windows-msvc"`
or `target="x86_64-unknown-linux-gnu"` when bundling an application for that
platform. Pass `gui=True` for the GUI executable; the default selects the installation
CLI. The API returns a path without copying or executing the binary. In an
editable source checkout, build and install a wheel first: root `bin/` is mapped
to the installed package only during packaging.

ARM64 and macOS binaries are not included yet. The Python client keeps its
historical installer by default. Opt in with `download_and_apply_update(gui=True)` to
hand verified, extracted files to the native GUI after confirmation.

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
- The optional GUI waits for its Python parent and runs an explicit restart
  command automatically after success. Its startup-only fallback preserves the historical installer.
  Elevation is not implemented in Rust; the standalone CLI still requires the
  application to be stopped manually.

## Next increments

1. Add a persistent crash-recovery journal and recovery UI.
2. Expand native desktop coverage and add Rust elevation support.
3. Define cleanup/retention policies for completed staging, job and backup trees.
4. Sign platform binaries and extend handling for bundles, links and OS package
   managers. Such installations need their own integration.
