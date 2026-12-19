"""Repository internals, ported from tufup 0.9.0 (MIT, Dennis)."""

import logging
import pathlib

# Third-party imports

# Local imports


logger = logging.getLogger(__name__)


class _Base:
    def __init__(self, dir_path: pathlib.Path | str | None):
        """
        dir_path: directory where all key files are stored
        encrypted: names of the keys that are (to be) encrypted
        key_map: maps top-level role names to lists of key names
        """
        if dir_path is None:
            dir_path = pathlib.Path.cwd()
        # enforce pathlib.Path
        self.dir_path = pathlib.Path(dir_path)
        if not self.dir_path.exists() and input(
            f"Create directory {self.dir_path}? [y]/n"
        ) in ["y", ""]:
            self.dir_path.mkdir(parents=True)
            print(f"Directory created: {self.dir_path}")


def _require[T](value: T | None, name: str) -> T:
    """Return value, or raise if it has not been loaded yet."""
    if value is None:
        raise RuntimeError(f"{name} not loaded")
    return value
