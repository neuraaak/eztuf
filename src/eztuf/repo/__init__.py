"""Repository internals, ported from tufup 0.9.0 (MIT, Dennis)."""

from eztuf.common import SUFFIX_PATCH as SUFFIX_PATCH
from eztuf.repo._archive import make_gztar_archive
from eztuf.repo._keys import Keys, load_signer, read_public_key, write_public_key
from eztuf.repo._repository import Repository
from eztuf.repo._roles import Roles, in_
from eztuf.repo._types import DEFAULT_EXPIRATION_DAYS as DEFAULT_EXPIRATION_DAYS
from eztuf.repo._types import (
    DEFAULT_KEY_MAP,
    DEFAULT_KEYS_DIR_NAME,
    DEFAULT_META_DIR_NAME,
    DEFAULT_REPO_DIR_NAME,
    DEFAULT_TARGETS_DIR_NAME,
    SUFFIX_JSON,
    SUFFIX_PUB,
)
from eztuf.repo._types import DEFAULT_THRESHOLDS as DEFAULT_THRESHOLDS
from eztuf.repo._types import RolesDict as RolesDict


def __getattr__(name: str):
    import warnings

    if name == "Base":
        from eztuf.repo._base import _Base

        warnings.warn(
            "repo.Base is internal; use Keys or Roles", DeprecationWarning, stacklevel=2
        )
        return _Base
    if name == "TOP_LEVEL_ROLE_NAMES":
        from tuf.api.metadata import TOP_LEVEL_ROLE_NAMES

        warnings.warn(
            "Import TOP_LEVEL_ROLE_NAMES from tuf.api.metadata",
            DeprecationWarning,
            stacklevel=2,
        )
        return TOP_LEVEL_ROLE_NAMES
    raise AttributeError(name)


__all__ = [
    "DEFAULT_KEY_MAP",
    "DEFAULT_KEYS_DIR_NAME",
    "DEFAULT_META_DIR_NAME",
    "DEFAULT_REPO_DIR_NAME",
    "DEFAULT_TARGETS_DIR_NAME",
    "in_",
    "Keys",
    "load_signer",
    "make_gztar_archive",
    "read_public_key",
    "Repository",
    "Roles",
    "SUFFIX_JSON",
    "SUFFIX_PUB",
    "write_public_key",
]
