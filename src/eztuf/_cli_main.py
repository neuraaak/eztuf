"""CLI dispatcher, ported from tufup 0.9.0 (MIT, Dennis)."""

from __future__ import annotations

import logging
import sys

from eztuf._version import __version__
from eztuf.repo import _cli

logger = logging.getLogger(__name__)


def main(args: list[str] | None = None) -> int:
    # show version before anything else
    print(f"eztuf {__version__}")

    # default to --help
    if args is None:
        args = sys.argv[1:] or ["--help"]

    # parse command line arguments
    options = _cli.get_parser().parse_args(args=args)

    # exit if version is requested (printed above)
    if options.version:
        return 0

    # cli debugging
    if options.debug:
        logging.basicConfig(level=logging.DEBUG, stream=sys.stdout, force=True)

    # process command
    try:
        options.func(options)
    except Exception as error:
        message = str(error).replace("\r", "\\r").replace("\n", "\\n")
        logger.error("Failed to process command: %s", message, exc_info=options.debug)
        return 1
    return 0
