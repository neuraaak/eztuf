# Bundled updater binaries

Release packages include the x86_64 Windows CLI and GUI executables and their
x86_64 GNU/Linux counterparts. Select a resource with:

```python
from eztuf import get_updater_path

native_cli = get_updater_path()
windows_cli = get_updater_path(target="x86_64-pc-windows-msvc")
linux_cli = get_updater_path(target="x86_64-unknown-linux-gnu")
windows_gui = get_updater_path(target="x86_64-pc-windows-msvc", gui=True)
```

Automatic selection uses the running machine's OS and architecture. Linux
selection requires glibc; the published Linux binaries are built on Ubuntu 22.04
and require compatible system libraries (glibc 2.35 or newer, plus the GUI's
graphics libraries). ARM64, macOS and musl Linux have no bundled native binary.

For application packaging, pass the **application's target**, even if it differs
from the build machine. Copy the returned file into the application bundle;
selection does not execute it or change the client's existing installation
backend by itself. To install through the GUI, use the client integration below.
`--demo` plays the same window with 48,000 simulated files, without touching the filesystem.

The function returns a path inside an ordinary unpacked wheel installation.
It raises `ValueError` for unsupported targets or hosts and `FileNotFoundError`
when a binary is absent. Source checkouts and incomplete local builds may not
contain the packaged resources. The repository build script writes to root
`bin/`; build and install a wheel to access them through this API.

## Install with the native GUI

Call this on the application main thread after `check_for_updates()`:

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
)
```

Python verifies/extracts the update first. The GUI confirms the operation, then
Python exits and Rust waits for process termination before copying. Closing the
window before confirmation returns `False` from `download_and_apply_update()`
and keeps the application running. Propagate this result in application wrappers;
a normal return alone does not mean installation was accepted. Set
`skip_confirmation=True` to accept automatically. The GUI shows actual progress,
errors and rollback results. By default, the application restarts automatically
3 seconds after a successful installation with the same executable and launch
arguments. Closing the window during that countdown skips the restart.

For a frozen executable, the default command is
`[sys.executable, *sys.argv[1:]]`. For Python scripts or modules, the original
interpreter options and entry point are preserved through `sys.orig_argv`
(including `-m` and `-c`). The working directory at handoff is retained, so
relative arguments keep their meaning.

Pass a complete command to replace the default, without appending the original
arguments:

```python
client.download_and_apply_update(
    gui=True,
    restart_command=[str(app_executable), "--do-something", "--but-not-like-that"],
)
```

A launch as `app.exe --do-something` therefore restarts identically by default;
the override above adds `--but-not-like-that` instead. Each argument is a
separate string; spaces and quotes need no shell escaping. To disable relaunch,
pass `restart_command=[]`; the completion window then offers **Close**.
These restart options apply to the native GUI, not the historical fallback.

### Match your application

Every option below is optional and only changes the look of the window.

| Option | Values | Effect |
| --- | --- | --- |
| `gui_theme` | `"system"` (default), `"light"`, `"dark"` | Colour theme |
| `gui_accent` | `"#RRGGBB"` | Badge, progress, primary button and background pattern |
| `gui_language` | `"system"` (default), `"en"`, `"fr"` | Language of the texts. `"system"` falls back to English |
| `gui_layout` | `"classic"` (default) or a layout below | Shape of the window and arrangement of its content |
| `gui_buttons` | `"rounded"` (default), `"pill"`, `"square"` | Shape of the buttons |
| `gui_icon` | Path to a PNG or ICO file | Replaces the initial of the application, and the window icon |
| `gui_background` | `"plain"` (default) or a pattern below | Decoration of the window |

```python
client.download_and_apply_update(
    gui=True,
    gui_accent="#0F766E",
    gui_buttons="pill",
    gui_icon=Path(__file__).parent / "assets" / "icon.png",
    gui_background="contours",
)
```

| Layout | Window |
| --- | --- |
| `"classic"` | Header, status, then one bar for the three steps |
| `"centered"` | Tall window, with the icon inside a progress ring |
| `"split"` | Icon and versions on a side panel, steps as a list |
| `"compact"` | Notification in the top right corner of the screen |

`"compact"` has no title bar and stays above the other windows. Its close
button does the same as closing the other windows, and is hidden while the update
is running. It grows downwards to show an error. On Linux under Wayland, the
desktop decides where the notification appears.

| Background | Pattern |
| --- | --- |
| `"cubes"` | Nested isometric cubes |
| `"data"` | Network of linked points |
| `"matrix"` | Falling characters |
| `"ripple"` | Dashes that swirl around the mouse pointer |
| `"contours"` | Contour lines of a map |
| `"circuit"` | Processor and its traces |
| `"orbits"` | Dots circling a core |

Patterns use the accent colour and stay faint behind the texts, which keep a
contrast of at least 4.5:1. They move only while the update is running, except
`"ripple"`, which also follows the mouse. The window cannot read the reduced
motion setting of the system: keep `"plain"` if your users rely on it.

An unknown value raises `ValueError` before the window opens. A missing or
unreadable icon does not stop the update: the window shows the initial instead.

The historical installer remains the default. `gui_fallback=True` permits it
only when the GUI cannot start or a legacy-only option is requested, before
mutation; the fallback still confirms the operation unless confirmation was
skipped. `gui_fallback=False` makes GUI startup failure explicit. There is no
fallback after the GUI has accepted the handoff. Rust overlays regular files;
purge and elevation remain historical-backend options.

The extracted staging directory, private job diagnostics (`request.json`,
`state.json`, `gui.log`) and backup are retained. The default backup is a unique
sibling of the app directory on the same filesystem; `backup_dir` can override
that location. Callers must control these trees and arrange cleanup after the
updater finishes. Rust rollback handles returned errors, not crashes/power loss.

Applications with their own lifecycle can use `install_gui_update` as an
installer callable, but must honor its main-thread/process-shutdown contract.
See the [Rust GUI protocol](https://github.com/neuraaak/eztuf/tree/main/src/updater/gui)
for the versioned process boundary and runtime requirements.

## API

::: eztuf.updater.get_updater_path
    options:
      show_source: false
      show_root_heading: true
      show_root_full_path: false
      show_signature_annotations: true
      docstring_style: google

::: eztuf.updater.install_gui_update
    options:
      show_source: false
      show_root_heading: true
      show_root_full_path: false
      show_signature_annotations: true
      docstring_style: google

::: eztuf.updater.GuiStartupError
