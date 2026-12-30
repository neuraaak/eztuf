# Desktop installer

The optional egui/eframe application has two mutually exclusive modes: real
installation through a versioned request from Python, and a filesystem-free demo.
It depends on the Rust installation library in `../`, never on Python. The CLI
and engine still build independently of the GUI and its graphics dependencies.

The window requests a centered position on the primary monitor at startup,
in both installation and demo modes. Placement is best effort: Wayland
compositors control window positioning and may ignore this request.

## Use from the Python client

Install a wheel that contains the native executables, then call this on the
application's main thread after `check_for_updates()`:

```python
client.download_and_apply_update(
    gui=True,
    gui_theme="system",
    gui_accent="#6C63FF",
    gui_language="system",
    gui_layout="classic",
    gui_buttons="rounded",
    gui_icon=None,
    gui_background="plain",
    # Optional override; omitted by default to retain the current launch args.
    restart_command=[str(app_executable), "--do-something", "--but-not-like-that"],
)
```

Python downloads/verifies targets with TUF, reconstructs patches and extracts a
fresh private staging directory. It copies the bundled GUI executable into a
private job directory outside the installation tree, so Windows can replace the
application's own bundled updater. The native window validates the request and
shows the real application name and versions. Clicking **Install and
restart** (or **Install** without a restart command) accepts the handoff;
**Later**, Escape or closing the window before confirmation keeps Python
running.
`skip_confirmation=True` accepts automatically, without terminal input.

After acceptance, Python raises `SystemExit(0)`. Rust waits for both the private
stdin lifetime gate to close and that exact parent process to terminate before
copying. The pipe remains open through Python's `atexit` callbacks, even when
`SystemExit` is caught. If shutdown does not complete within 60 seconds, the GUI
shows an error without installing. Do not invoke this synchronous handoff from a
background thread: `SystemExit` would only exit that thread. It is not a request
to forcibly terminate a running process.

A worker thread applies the verified staging tree through `InstallPlan`; the GUI
uses actual file-count progress and the real installation result. The window
cannot close while the worker is active. Returned installation errors trigger
core rollback, with incomplete recovery explicitly reported in the details.
Real errors offer **Close**, not an unsafe automatic retry; when the copy
failed and every original was restored, they offer **Reopen the application**
instead (the previous version), plus **Copy details**. On success, the
application restarts with the original launch arguments after a
3-second countdown and closes the window, without any button; closing the
window during the countdown skips the restart. If the restart cannot be
spawned, the window stays open with the error. `restart_command=None` (the
default) preserves the frozen application command, or the Python interpreter
options and script/module entry point. The current working directory is
recorded at handoff and restored for restart. Provide a complete executable and
argument list to override the command; it replaces, rather than extends, the
original arguments. Use `restart_command=[]` to disable relaunch and offer
**Close** at completion. Restart uses no shell.

`gui_fallback=True` keeps the historical Python/robocopy installer as a fallback
when the GUI cannot start. A fallback is also used for unsupported legacy options
such as purge/elevation. It still asks for confirmation unless skipped. There is
no fallback after GUI acceptance or an installation failure. Set
`gui_fallback=False` to require Rust and fail before handoff instead.

The Rust installer is an overlay: no purge, elevation, symlink-containing bundles
or package-manager integration. Source/destination must be under the caller's
exclusive control, and the backup must be a new directory on the destination
filesystem. The default backup is a unique sibling of the application directory;
pass `backup_dir=...` when a different location on that filesystem is needed.
Staging, backups and the private job directory are retained for recovery and
caller-managed cleanup. Crash/power-loss recovery is not implemented.

## Appearance and demo

```sh
cargo run --manifest-path src/updater/gui/Cargo.toml --locked -- --demo
cargo run --manifest-path src/updater/gui/Cargo.toml --locked -- --demo --theme dark --accent "#6C63FF"
cargo run --manifest-path src/updater/gui/Cargo.toml --locked -- --demo --scenario error
cargo run --manifest-path src/updater/gui/Cargo.toml --locked -- --demo --language fr --buttons pill --background ripple --icon icon.png
cargo run --manifest-path src/updater/gui/Cargo.toml --locked -- --demo --layout compact
```

- `--theme light|dark|system`: default `system`, following the native backend's
  theme notifications where available. egui falls back to dark when no system
  preference is reported.
- `--accent "#RRGGBB"`: default `#6C63FF`, coloring the application badge,
  progress and the primary button. Button text switches between black and white for contrast.
- `--language en|fr`: defaults to the system language, or English without a
  translation. Texts live in `src/locales/*.json`; to add a language, add its
  file and its entry in `src/i18n.rs`.
- `--layout classic|centered|split|compact`: default `classic`. `centered` is a
  tall window with the icon in a progress ring, `split` shows the icon on a side
  panel and the steps as a list, and `compact` is a borderless notification, kept
  above other windows in the top right corner of the primary monitor. It has
  its own close button, hidden while files are replaced. Its rounded corners
  need a compositor, which Windows and usual Linux desktops have; without one
  they are black. Wayland compositors choose its position themselves.
- `--buttons rounded|pill|square`: default `rounded`.
- `--icon FILE`: PNG or ICO, recognized by content, replacing the initial in the
  badge and the window icon. An unusable file is reported in `gui.log` and ignored.
- `--background plain|cubes|data|matrix|ripple|contours|circuit|orbits`: default
  `plain`. Patterns are drawn with the accent, limited so that texts keep a 4.5:1
  contrast. They move only while the update is running; `ripple` also follows the
  pointer, then the window stops repainting.
- Text uses the bundled [Inter](https://rsms.me/inter/) font (Regular and
  Medium, SIL Open Font License 1.1, see `fonts/OFL.txt`). egui's own fonts cover
  the glyphs Inter lacks.
- `--demo` plays the real installation window (same layout, texts and
  countdown) with simulated progress, without touching files or restarting
  anything. `--scenario success|no-restart|error` picks the outcome (default
  `success`).
- The classic window is a single surface fitted to its content: application
  badge, name and versions, a status headline with one plain sentence, then a
  bar split into the three real steps (closing the application, installing with
  file-count progress, restarting). Errors add collapsible technical details.

## Process protocol v1

Python invokes the copied GUI as `--install /private/job/request.json`, with an
open stdin pipe and optional appearance arguments. The UTF-8 JSON object has
`protocol: 1`, absolute `source`, `destination`, `backup`, `parent_pid`, `app_name`,
`current_version`, `new_version`, and optional `restart` (argv list),
`restart_cwd` (absolute working directory), and `auto_start`. Older requests
without `restart_cwd` retain the destination directory as their restart working
directory. An empty `restart` list disables relaunch.
Unknown fields or versions, overlapping paths and an existing backup are rejected
before readiness. The request must come from the trusted application; Rust does
not implement TUF or independently establish trust in that staging tree.

The GUI atomically replaces `state.json` in the same private directory with
`protocol`, `state` and `message`. States are `ready`, `accepted`, `completed` and
`failed`. `gui.log` captures diagnostics. Python waits for acceptance before
exiting; Rust cannot copy while Python owns the lifetime gate. Completion/error
state and backups remain available after the window closes. Copy these files
only into a directory controlled by the updater owner; do not expose the request
as a public IPC endpoint.

## Build and validate

Rust 1.85+ is required. Build separately per OS/architecture:

```sh
cargo fmt --manifest-path src/updater/gui/Cargo.toml --check
cargo clippy --manifest-path src/updater/gui/Cargo.toml --locked --all-targets -- -D warnings
cargo test --manifest-path src/updater/gui/Cargo.toml --locked
cargo build --manifest-path src/updater/gui/Cargo.toml --locked
python .scripts/build/build_updater.py --component gui
```

Windows release builds hide the console; debug builds keep terminal diagnostics.
Linux needs X11/Wayland, OpenGL/EGL and XKB runtime libraries. Real client handoff
has been exercised on the Cloud Linux desktop. The installer is stable on
Windows and Linux. The maintainer manually validated Windows operation with
eztuf 0.4; a fresh Windows test on the 1.0 release branch
is planned during review. The existing CI builds and tests both native Windows
MSVC and GNU/Linux targets.

The opt-in Python integration test exercises the actual client, signed fixture
metadata/cached targets, parent-process gate and Rust installation on a desktop:

```sh
EZTUF_GUI_E2E_BINARY=/absolute/path/to/eztuf-updater-gui uv run pytest --no-cov tests/test_updater_gui_e2e.py
```

The test uses disposable application files and terminates its own GUI process
when finished. It is skipped in ordinary headless test runs.
