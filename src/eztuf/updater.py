"""Locate bundled standalone updater binaries.

eztuf is a fork of tufup (MIT License, Copyright (c) 2022 Dennis).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Any

    from eztuf.types import Installer, Theme


import atexit
import json
import logging
import math
import os
import platform
import re
import shutil

# Only the trusted bundled GUI is launched, with an argument vector and no shell.
import subprocess  # nosec B404
import sys
import tempfile
import time
import uuid
from pathlib import Path

from eztuf.types import GuiBackground, GuiButtons, GuiLanguage, GuiLayout

__all__ = ["GuiStartupError", "get_updater_path", "install_gui_update"]

logger = logging.getLogger(__name__)
_active_gui: subprocess.Popen | None = None

_LANGUAGES: tuple[str, ...] = GuiLanguage.__value__.__args__
_LAYOUTS: tuple[str, ...] = GuiLayout.__value__.__args__
_BUTTONS: tuple[str, ...] = GuiButtons.__value__.__args__
_BACKGROUNDS: tuple[str, ...] = GuiBackground.__value__.__args__
_TARGETS = {
    "x86_64-pc-windows-msvc": ".exe",
    "x86_64-unknown-linux-gnu": "",
}


def get_updater_path(target: str | None = None, *, gui: bool = False) -> Path:
    """Return the installed updater binary for the selected target.

    Args:
        target: Rust target triple. Defaults to the current OS and architecture.
            An explicit target can differ from the host when bundling an app.
        gui: Select the GUI prototype instead of the installation CLI. The GUI
            accepts ``--demo`` or the versioned installation request protocol.

    Returns:
        Path to the binary in this installation's ``eztuf/bin`` directory.
        The file is neither copied nor executed.

    Raises:
        ValueError: The target, host architecture or Linux C library is unsupported.
        FileNotFoundError: The selected binary is absent, for example in a source
            checkout or a locally built wheel that omits this target.

    Standard wheel installations unpack these resources onto the filesystem.
    Applications must include the selected file explicitly in their own bundle.
    """
    if target is None:
        system = platform.system()
        machine = platform.machine().lower()
        if machine not in {"amd64", "x86_64"} or system not in {"Windows", "Linux"}:
            raise ValueError(f"No bundled updater for {system}/{machine}.")
        if system == "Windows":
            target = "x86_64-pc-windows-msvc"
        else:
            libc, _ = platform.libc_ver()
            if libc != "glibc":
                raise ValueError("The bundled Linux updater requires glibc.")
            target = "x86_64-unknown-linux-gnu"
    if target not in _TARGETS:
        raise ValueError(
            f"Unsupported updater target: {target!r}. "
            f"Supported targets: {', '.join(_TARGETS)}."
        )
    binary = "eztuf-updater-gui" if gui else "eztuf-updater"
    path = (
        Path(__file__).resolve().parent / "bin" / target / f"{binary}{_TARGETS[target]}"
    )
    if not path.is_file():
        raise FileNotFoundError(
            f"Updater binary is not included in this installation: {path}"
        )
    return path


def install_gui_update(
    src_dir: Path,
    dst_dir: Path,
    *,
    theme: Theme = "system",
    accent: str = "#6C63FF",
    language: GuiLanguage = "system",
    buttons: GuiButtons = "rounded",
    icon: str | Path | None = None,
    background: GuiBackground = "plain",
    layout: GuiLayout = "classic",
    app_name: str = "Application",
    current_version: str = "",
    new_version: str = "",
    restart_command: list[str] | None = None,
    auto_start: bool = False,
    backup_dir: Path | None = None,
    startup_timeout: float = 15.0,
    fallback: Installer | None = None,
    confirm: Callable[[str], bool] | None = None,
    **legacy_options: Any,
) -> bool:
    """Install verified, extracted files with the standalone GUI.

    Call on the application's main thread. After GUI confirmation, this exits
    Python; Rust waits for the stdin lifetime gate AND process termination before
    applying files. Cancellation returns False and leaves the application running.
    A legacy fallback returning None or True reports a successful handoff.
    Appearance is passed to the GUI: ``language`` ("system" picks English when
    there is no translation), ``buttons`` shape, ``icon`` (PNG or ICO file shown
    instead of the application's initial), ``background`` pattern and window
    ``layout``. An unusable icon is only logged: it never prevents the update. By default, the application restarts with
    its invocation arguments and current working directory. Supply a complete
    restart_command argument list to override it, or [] to disable restarting.

    ``fallback`` is called only if the GUI cannot start, before acceptance or any
    installation writes. Unsupported legacy options also use this path. There is
    no fallback after GUI acceptance. Backups and state.json are retained for
    diagnostics. Requires a bundled binary in an installed wheel.
    """
    global _active_gui
    if _active_gui is not None and _active_gui.poll() is None:
        raise RuntimeError("An accepted GUI handoff is already active")
    _validate_gui_options(theme, accent, restart_command, startup_timeout)
    appearance = [
        "--theme",
        theme,
        "--accent",
        accent,
        *_appearance_arguments(language, buttons, icon, background, layout),
    ]
    restart = _restart_command(restart_command)
    source, destination = Path(src_dir).resolve(), Path(dst_dir).resolve()
    options = dict(legacy_options)
    if not options.get("purge_dst_dir"):
        options.pop("purge_dst_dir", None)
        options.pop("exclude_from_purge", None)
    if not options.get("as_admin"):
        options.pop("as_admin", None)
    if options:
        return _use_fallback(
            RuntimeError(
                "The Rust installer does not support these options: "
                + ", ".join(options)
            ),
            fallback,
            source,
            destination,
            auto_start,
            legacy_options,
            confirm,
        )
    backup = _prepare_backup(source, destination, backup_dir)
    try:
        binary = get_updater_path(gui=True)
        job = Path(tempfile.mkdtemp(prefix="eztuf-install-"))
        executable = job / binary.name
        shutil.copy2(binary, executable)
        request = {
            "protocol": 1,
            "source": str(source),
            "destination": str(destination),
            "backup": str(backup),
            "parent_pid": os.getpid(),
            "app_name": app_name,
            "current_version": current_version,
            "new_version": new_version,
            "restart": restart,
            "restart_cwd": str(Path.cwd()),
            "auto_start": auto_start,
        }
        request_path = job / "request.json"
        request_path.write_text(json.dumps(request), encoding="utf-8")
        process = _start_gui(executable, request_path, appearance, startup_timeout)
    except (OSError, GuiStartupError) as error:
        return _use_fallback(
            error, fallback, source, destination, auto_start, legacy_options, confirm
        )
    if process is not None:
        # Keep the pipe open until interpreter shutdown, including if SystemExit
        # is caught or this function was incorrectly called on a worker thread.
        _active_gui = process
        atexit.register(_release_gate, process)
        raise SystemExit(0)
    return False


def _prepare_backup(source: Path, destination: Path, backup_dir: Path | None) -> Path:
    if not source.is_dir() or not destination.is_dir():
        raise ValueError("Source and destination must be existing directories")
    if (
        source == destination
        or source in destination.parents
        or destination in source.parents
    ):
        raise ValueError("Source and destination must not overlap")
    backup = (
        Path(backup_dir).resolve()
        if backup_dir
        else destination.parent
        / (f".{destination.name}-eztuf-backup-{uuid.uuid4().hex}")
    )
    if backup.exists() or any(
        backup == root or backup in root.parents or root in backup.parents
        for root in (source, destination)
    ):
        raise ValueError(
            "Backup must be a new path separate from source and destination"
        )
    if destination.stat().st_dev != backup.parent.stat().st_dev:
        raise ValueError("Backup must be on the destination filesystem")
    return backup


class GuiStartupError(RuntimeError):
    """The native window failed before accepting installation ownership."""


def _restart_command(command: list[str] | None) -> list[str]:
    if command is not None:
        return command.copy()
    if not sys.executable:
        raise ValueError("Cannot detect restart executable; provide restart_command")
    # Frozen bootloaders expose application arguments through sys.argv. For an
    # interpreter, orig_argv retains -m/-c, interpreter flags and the entry point.
    argv = sys.argv if getattr(sys, "frozen", False) else sys.orig_argv
    return [sys.executable, *argv[1:]]


def _validate_gui_options(
    theme: Theme, accent: str, restart_command: list[str] | None, startup_timeout: float
) -> None:
    if theme not in {"light", "dark", "system"}:
        raise ValueError("theme must be light, dark or system")
    if not isinstance(accent, str) or re.fullmatch(r"#?[0-9a-fA-F]{6}", accent) is None:
        raise ValueError("accent must be an RGB hex color (#RRGGBB)")
    if startup_timeout <= 0 or not math.isfinite(startup_timeout):
        raise ValueError("startup_timeout must be positive and finite")
    if restart_command is not None and (
        not isinstance(restart_command, list)
        or any(not isinstance(arg, str) or "\0" in arg for arg in restart_command)
        or (bool(restart_command) and not restart_command[0])
    ):
        raise ValueError(
            "restart_command must be a list of arguments with a nonempty executable"
        )


def _appearance_arguments(
    language: GuiLanguage,
    buttons: GuiButtons,
    icon: str | Path | None,
    background: GuiBackground,
    layout: GuiLayout,
) -> list[str]:
    if language not in _LANGUAGES:
        raise ValueError(f"language must be one of {', '.join(_LANGUAGES)}")
    if buttons not in _BUTTONS:
        raise ValueError(f"buttons must be one of {', '.join(_BUTTONS)}")
    if background not in _BACKGROUNDS:
        raise ValueError(f"background must be one of {', '.join(_BACKGROUNDS)}")
    if layout not in _LAYOUTS:
        raise ValueError(f"layout must be one of {', '.join(_LAYOUTS)}")
    arguments = [
        "--layout",
        layout,
        "--buttons",
        buttons,
        "--background",
        background,
    ]
    # Without this option, the GUI follows the system language itself.
    if language != "system":
        arguments += ["--language", language]
    if icon is not None:
        # The GUI runs in its private job directory: relative paths end here.
        path = Path(icon).resolve()
        if path.is_file():
            arguments += ["--icon", str(path)]
        else:
            logger.warning("GUI icon ignored, not a file: %s", path)
    return arguments


def _start_gui(
    executable: Path, request_path: Path, appearance: list[str], timeout: float
) -> subprocess.Popen[bytes] | None:
    job = request_path.parent
    with (job / "gui.log").open("wb") as log:
        process = subprocess.Popen(  # nosec B603
            [
                str(executable),
                "--install",
                str(request_path),
                *appearance,
            ],
            stdin=subprocess.PIPE,
            stdout=log,
            stderr=log,
            cwd=job,
            start_new_session=os.name != "nt",
        )
    try:
        return _wait_for_acceptance(process, job, timeout)
    except BaseException:
        # The parent still holds the gate. Stop this child before any fallback.
        if process.poll() is None:
            process.kill()
        process.wait()
        _release_gate(process)
        raise


def _read_gui_state(job: Path) -> str | None:
    path = job / "state.json"
    if not path.is_file():
        return None
    state = json.loads(path.read_text(encoding="utf-8"))
    if state.get("protocol") != 1:
        raise GuiStartupError("Unsupported GUI handshake protocol")
    value = state.get("state")
    if value == "failed":
        raise RuntimeError(state.get("message", "GUI installation failed"))
    if value not in {"ready", "accepted"}:
        raise RuntimeError(f"Unexpected GUI state before handoff: {value}")
    return value


def _gui_exited(process: subprocess.Popen[bytes], job: Path, ready: bool) -> bool:
    if process.poll() is None:
        return False
    if ready and process.returncode == 0:
        _release_gate(process)
        return True  # window closed before confirmation
    raise GuiStartupError(f"GUI exited before installation; see {job / 'gui.log'}")


def _wait_for_acceptance(
    process: subprocess.Popen[bytes], job: Path, timeout: float
) -> subprocess.Popen[bytes] | None:
    ready = False
    deadline = time.monotonic() + timeout
    try:
        while True:
            state = _read_gui_state(job)
            ready = ready or state in {"ready", "accepted"}
            if _gui_exited(process, job, ready):
                return None
            if state == "accepted":
                return process
            if not ready and time.monotonic() >= deadline:
                raise GuiStartupError(f"GUI startup timed out; see {job / 'gui.log'}")
            time.sleep(0.05)
    except (GuiStartupError, OSError) as error:
        if ready:
            raise RuntimeError(str(error)) from error
        raise


def _release_gate(process: subprocess.Popen[bytes]) -> None:
    if process.stdin is not None:
        process.stdin.close()


def _use_fallback(
    error: Exception,
    fallback: Installer | None,
    source: Path,
    destination: Path,
    auto_start: bool,
    options: dict[str, Any],
    confirm: Callable[[str], bool] | None = None,
) -> bool:
    if fallback is None:
        raise error
    logger.warning("GUI unavailable before installation: %s", error)
    if not auto_start and (
        confirm is None or not confirm(f"Install update in {destination}? [y]/n")
    ):
        return False
    return fallback(src_dir=source, dst_dir=destination, **options) is not False
