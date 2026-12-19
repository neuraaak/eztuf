# ///////////////////////////////////////////////////////////////
# EZTUF - Shared test helpers
# Project: eztuf
# ///////////////////////////////////////////////////////////////

# ///////////////////////////////////////////////////////////////
# IMPORTS
# ///////////////////////////////////////////////////////////////
# Standard library imports
import contextlib
import logging
import os
import pathlib
import sys
import unittest
from tempfile import TemporaryDirectory

# ///////////////////////////////////////////////////////////////
# CONSTANTS
# ///////////////////////////////////////////////////////////////

logger = logging.getLogger(__name__)

BASE_DIR = pathlib.Path(__file__).resolve().parent
TEST_REPO_DIR = BASE_DIR / "data" / "repository"

# facilitate running tests from command line using `python -m unittest`
sys.path.append(str(BASE_DIR.parent / "src"))


# ///////////////////////////////////////////////////////////////
# HELPER FUNCTIONS
# ///////////////////////////////////////////////////////////////


def _create_cwd_change_generator():
    """
    Returns a generator that creates a temporary directory and makes it the
    current working directory.

    TemporaryDirectory can also be used without context management, as it is
    cleaned up automatically. Nevertheless, it is neater to use an explicit
    context manager here.

    Also see example in docs:
    https://docs.python.org/3/library/contextlib.html#contextlib.contextmanager
    """
    # based on the pytest cleandir trick
    original_cwd = str(pathlib.Path.cwd())
    with TemporaryDirectory() as temp_dir:
        os.chdir(temp_dir)
        logger.debug("cwd changed temporarily to %s", temp_dir)
        yield temp_dir
        # the first time next() is called, we stop here, so the temp dir will
        # remain in context until the second call to next(), which will raise
        # StopIteration
        os.chdir(original_cwd)
        logger.debug("cwd changed back to %s", original_cwd)


# ///////////////////////////////////////////////////////////////
# CLASSES
# ///////////////////////////////////////////////////////////////


class TempDirTestCase(unittest.TestCase):
    """
    Creates a temporary directory for the duration of each test.

    The temporary directory becomes the current working directory (cwd),
    and it is accessible as a pathlib.Path, for convenience.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.change_cwd = _create_cwd_change_generator()

    def setUp(self) -> None:
        self.temp_dir = next(self.change_cwd)
        self.temp_dir_path = pathlib.Path(self.temp_dir)

    def tearDown(self) -> None:
        with contextlib.suppress(StopIteration):
            next(self.change_cwd)
        self.temp_dir = None
        self.temp_dir_path = None
