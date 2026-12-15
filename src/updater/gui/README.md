# Desktop prototype

An optional egui/eframe application, built independently of both the installation
engine and Python. This first interface is a **demo only**: it simulates progress,
success and failure without downloading, copying or installing any files. It does
not depend on the installer crate or launch the Python client.

## Preview

From the repository root, with Rust 1.85+ and a graphical desktop:

```sh
cargo run --manifest-path src/updater/gui/Cargo.toml --locked -- --demo
cargo run --manifest-path src/updater/gui/Cargo.toml --locked -- --demo --theme dark --accent "#6C63FF"
cargo run --manifest-path src/updater/gui/Cargo.toml --locked -- --demo --theme light --accent "#009978"
```

The `--demo` flag is required. Invalid arguments are rejected before creating a
window. The GUI has its own Cargo manifest and lockfile, so the existing headless
CLI and library do not acquire a graphics dependency or require a display.

- `--theme light|dark|system`: default `system`. System mode follows the theme
  reported by the native backend, including theme-change notifications where
  available. egui falls back to dark when no system preference is reported.
- `--accent "#RRGGBB"`: RGB hex, default `#6C63FF`. Use double quotes so the
  command also works in Windows Command Prompt (`cmd.exe`), where single quotes
  are passed literally. The accent colors the logo, progress bar, step markers,
  primary button and interactive outlines. Button text switches between black and white for
  contrast. Invalid colors are rejected.
- The window lets you select all three theme modes, choose a color preset, or
  edit the hex color. Invalid edits display a hint and keep the last valid accent.
  Settings are in-memory only; the prototype does not persist preferences.

Use **Lancer la démo** to run a twelve-second simulation, **Rejouer la démo** to
repeat it, and **Simuler une erreur** to view the error state and retry. The
appearance controls are included for reviewing this prototype; the eventual
integration can pass branding and theme preferences from the host application.
The interface currently uses French copy. Translation is future work.

## Validate

To collect release binaries for distribution, use the shared
[local build script](../README.md#collect-release-binaries-locally). Pass
`--component gui` to build only this prototype.

Windows debug builds keep the console available for argument and startup errors.
Release builds use the Windows GUI subsystem to avoid opening a console window.

```sh
cargo fmt --manifest-path src/updater/gui/Cargo.toml --check
cargo clippy --manifest-path src/updater/gui/Cargo.toml --locked --all-targets -- -D warnings
cargo test --manifest-path src/updater/gui/Cargo.toml --locked
cargo build --manifest-path src/updater/gui/Cargo.toml --locked
```

The GUI needs the usual native graphics libraries for the target platform. On
Linux, use an X11 or Wayland desktop with OpenGL/EGL and the XKB runtime libraries.
Build a separate executable for each OS/architecture. Native execution has been
checked on the Cloud Linux desktop; Windows and macOS GUI execution is pending.

The next implementation step is a process protocol and event bridge to the
installation engine. No real update, rollback, shutdown or restart is performed
by this GUI. Its progress and error messages must not be interpreted as the
result of a real installation.
