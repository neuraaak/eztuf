# ///////////////////////////////////////////////////////////////
# EZTUF - Package entry point
# Project: eztuf
# ///////////////////////////////////////////////////////////////

"""eztuf: automated application updates built on python-tuf.

Fork of tufup (https://github.com/dennisvang/tufup) by Dennis,
updated to track recent python-tuf releases. This module is ported from
tufup 0.9.0 (MIT License, Copyright (c) 2022 Dennis).
"""

# ///////////////////////////////////////////////////////////////
# IMPORTS
# ///////////////////////////////////////////////////////////////
# Standard library imports
import logging
import sys

# Local imports
from eztuf._version import __version__
from eztuf.exceptions import EztufError, RepositoryError, UpdateError
from eztuf.repo import _cli
from eztuf.updater import get_updater_path, install_gui_update

# ///////////////////////////////////////////////////////////////
# CONSTANTS
# ///////////////////////////////////////////////////////////////

logger = logging.getLogger(__name__)


# ///////////////////////////////////////////////////////////////
# FUNCTIONS
# ///////////////////////////////////////////////////////////////


def main(args=None):
    # show version before anything else
    print(f"eztuf {__version__}")

    # default to --help
    if args is None:
        args = sys.argv[1:] or ["--help"]

    # parse command line arguments
    options = _cli.get_parser().parse_args(args=args)

    # exit if version is requested (printed above)
    if options.version:
        return

    # cli debugging
    if options.debug:
        logging.basicConfig(level=logging.DEBUG, stream=sys.stdout, force=True)

    # process command
    try:
        options.func(options)
    except Exception:  # noqa
        logger.exception(f"Failed to process command: {args}")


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
    main()
