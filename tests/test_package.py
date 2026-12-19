# ///////////////////////////////////////////////////////////////
# EZTUF - Package smoke tests
# Project: eztuf
# ///////////////////////////////////////////////////////////////

"""Smoke tests for the eztuf package."""

# ///////////////////////////////////////////////////////////////
# IMPORTS
# ///////////////////////////////////////////////////////////////
# Standard library imports
import re
from unittest import TestCase

# Third-party imports
import pytest
import tuf
from packaging.version import Version

# Local imports
import eztuf

# ///////////////////////////////////////////////////////////////
# HELPER FUNCTIONS
# ///////////////////////////////////////////////////////////////


@pytest.mark.unit
def test_version_is_semver() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", eztuf.__version__)


@pytest.mark.unit
def test_version_matches_pyproject() -> None:
    import pathlib
    import tomllib

    root = pathlib.Path(__file__).resolve().parents[1]
    data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["version"] == eztuf.__version__


# ///////////////////////////////////////////////////////////////
# TESTS
# ///////////////////////////////////////////////////////////////


# Ported from tufup 0.9.0 (tests/test_package.py)
class PackageTests(TestCase):
    def test_tuf_version(self):
        # quick & dirty regression test for issue 44
        self.assertGreaterEqual(Version(tuf.__version__), Version("2"))


@pytest.mark.unit
def test_client_import_does_not_load_repository_tools():
    import subprocess
    import sys

    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; import eztuf.client; assert not any(name == 'eztuf.repo' or name.startswith('eztuf.repo.') for name in sys.modules)",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.unit
def test_legacy_names_are_deprecated_without_breaking_imports():
    from tuf.api.metadata import TOP_LEVEL_ROLE_NAMES

    import eztuf.client
    import eztuf.repo

    with pytest.warns(DeprecationWarning, match="TOP_LEVEL_ROLE_NAMES"):
        assert eztuf.repo.TOP_LEVEL_ROLE_NAMES == TOP_LEVEL_ROLE_NAMES
    with pytest.warns(DeprecationWarning, match="repo.Base"):
        assert eztuf.repo.Base is not None
    with pytest.warns(DeprecationWarning, match="DEFAULT_EXTRACT_DIR"):
        assert eztuf.client.DEFAULT_EXTRACT_DIR.name == "tufup"
