"""Smoke tests for the eztuf package."""

import re

import pytest

import eztuf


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
