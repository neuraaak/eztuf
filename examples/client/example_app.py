# ///////////////////////////////////////////////////////////////
# EZTUF - Client example application
# Project: eztuf
# ///////////////////////////////////////////////////////////////

"""
Minimal application that checks for updates and installs them with eztuf.

Ported from tufup 0.9.0 (MIT License, Copyright (c) 2022 Dennis), and
adapted to python-tuf 7: the trusted root metadata is passed to the client as
`bootstrap`.

To get started, create the example repository, then serve its content on
localhost (from a clone of eztuf, in two terminals):

    uv run python examples/repo/repo_workflow_example.py
    uv run python -m http.server -d examples/repo/repository

Then run this app:

    uv run python examples/client/example_app.py

It finds the latest final release (2.0: pass `pre="rc"` or `pre="a"` to
`check_for_updates` to accept pre-releases), downloads it, asks for
confirmation and installs it in examples/client/programs. On Windows and
macOS the default installer moves the files into place and exits the app; on
other platforms, which eztuf has no installer for, this example copies the
files instead.
"""

# ///////////////////////////////////////////////////////////////
# IMPORTS
# ///////////////////////////////////////////////////////////////
# Standard library imports
import logging
import pathlib
import platform
import shutil

# Local imports
from eztuf.client import Client

# ///////////////////////////////////////////////////////////////
# CONSTANTS
# ///////////////////////////////////////////////////////////////

logger = logging.getLogger(__name__)

# App info
APP_NAME = "example_app"  # BEWARE: app name cannot contain whitespace
CURRENT_VERSION = "1.0"

# For this example, all files are stored in the examples/client directory.
# On Windows, a typical location for the BASE_DIR would be %PROGRAMDATA%\MyApp
# (per-machine), or %LOCALAPPDATA%\MyApp (per-user).
BASE_DIR = pathlib.Path(__file__).resolve().parent

# For this example, the trusted root metadata is read from the repository
# example. A real app ships it with its distribution (e.g. in the bundle).
TRUSTED_ROOT_PATH = BASE_DIR.parent / "repo" / "repository" / "metadata" / "1.root.json"

# On Windows, typical app installation locations are %PROGRAMFILES%\MyApp
# (per-machine) or %LOCALAPPDATA%\Programs\MyApp (per-user). Also see:
# https://learn.microsoft.com/en-us/windows/win32/msi/installation-context
APP_INSTALL_DIR = BASE_DIR / "programs" / APP_NAME

# App directories
CACHE_DIR = BASE_DIR / "cache"
METADATA_DIR = CACHE_DIR / "metadata"
TARGET_DIR = CACHE_DIR / "targets"

# Update-server urls
METADATA_BASE_URL = "http://localhost:8000/metadata/"
TARGET_BASE_URL = "http://localhost:8000/targets/"


# ///////////////////////////////////////////////////////////////
# FUNCTIONS
# ///////////////////////////////////////////////////////////////


def main() -> None:
    # The app must ensure dirs exist
    for dir_path in [APP_INSTALL_DIR, METADATA_DIR, TARGET_DIR]:
        dir_path.mkdir(exist_ok=True, parents=True)

    # The app must be shipped with a trusted root metadata file, which lists
    # all trusted keys and TUF roles. Passing its content as `bootstrap` makes
    # it the trust anchor: newer root versions are downloaded and verified
    # against it.
    client = Client(
        app_name=APP_NAME,
        app_install_dir=APP_INSTALL_DIR,
        current_version=CURRENT_VERSION,
        metadata_dir=METADATA_DIR,
        metadata_base_url=METADATA_BASE_URL,
        target_dir=TARGET_DIR,
        target_base_url=TARGET_BASE_URL,
        refresh_required=False,
        bootstrap=TRUSTED_ROOT_PATH.read_bytes(),
    )

    # Perform update
    if client.check_for_updates():
        install = None if platform.system() in ("Windows", "Darwin") else _copy_install
        client.download_and_apply_update(
            confirm=lambda prompt: input(prompt) in {"", "y"}, install=install
        )


# ------------------------------------------------
# PRIVATE HELPERS
# ------------------------------------------------


def _copy_install(src_dir: pathlib.Path, dst_dir: pathlib.Path) -> None:
    """Copy the extracted update into place (no restart): demo only."""
    shutil.copytree(src_dir, dst_dir, dirs_exist_ok=True)
    logger.info("update installed in %s", dst_dir)


# ///////////////////////////////////////////////////////////////
# MAIN ENTRY POINT
# ///////////////////////////////////////////////////////////////

if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    main()
