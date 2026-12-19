"""Public errors raised by eztuf applications and repository clients."""

from __future__ import annotations


class EztufError(Exception):
    """Base class for recoverable eztuf failures."""


class RepositoryError(EztufError):
    """Required repository metadata could not be refreshed."""


class UpdateError(EztufError):
    """An update could not be downloaded, prepared or installed."""


__all__ = ["EztufError", "RepositoryError", "UpdateError"]
