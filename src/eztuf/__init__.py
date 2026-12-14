# ///////////////////////////////////////////////////////////////
# EZTUF - Package entry point
# Project: eztuf
# ///////////////////////////////////////////////////////////////

"""eztuf: automated application updates built on python-tuf.

Fork of tufup (https://github.com/dennisvang/tufup) by Dennis,
updated to track recent python-tuf releases.

Version 0.0.1 reserves the package name. It ships no update logic yet.
"""

from __future__ import annotations

from ._version import __version__

__all__ = ["__version__"]
