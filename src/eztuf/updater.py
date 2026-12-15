"""Locate bundled standalone updater binaries.

eztuf is a fork of tufup (MIT License, Copyright (c) 2022 Dennis).
"""

import platform
from pathlib import Path

__all__ = ["get_updater_path"]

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
            requires ``--demo`` and does not install updates.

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
