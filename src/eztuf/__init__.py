# ///////////////////////////////////////////////////////////////
# EZTUF - Package entry point
# Project: eztuf
# ///////////////////////////////////////////////////////////////

"""eztuf: automated application updates built on python-tuf.

Fork of tufup (https://github.com/dennisvang/tufup) by Dennis,
updated to track recent python-tuf releases. This module is ported from
tufup 0.9.0 (MIT License, Copyright (c) 2022 Dennis).
"""

from __future__ import annotations

# ///////////////////////////////////////////////////////////////
# IMPORTS
# ///////////////////////////////////////////////////////////////
# Standard library imports
import logging
import sys

# Local imports
from eztuf._version import __version__
from eztuf.exceptions import EztufError, RepositoryError, UpdateError
from eztuf.updater import get_updater_path, install_gui_update

# ///////////////////////////////////////////////////////////////
# CONSTANTS
# ///////////////////////////////////////////////////////////////

logger = logging.getLogger(__name__)


# ///////////////////////////////////////////////////////////////
# FUNCTIONS
# ///////////////////////////////////////////////////////////////


def main(args: list[str] | None = None) -> int:
    """Run the CLI, importing repository tools only when invoked."""
    from eztuf._cli_main import main as cli_main

    return cli_main(args)


# ///////////////////////////////////////////////////////////////
# PUBLIC API
# ///////////////////////////////////////////////////////////////

__all__ = [
    "EztufError",
    "RepositoryError",
    "UpdateError",
    "__version__",
    "get_updater_path",
    "install_gui_update",
    "main",
]


# ///////////////////////////////////////////////////////////////
# MAIN ENTRY POINT
# ///////////////////////////////////////////////////////////////


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    sys.exit(main())
