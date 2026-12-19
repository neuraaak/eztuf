"""Repository internals, ported from tufup 0.9.0 (MIT, Dennis)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from eztuf.types import RolesDict


# Third-party imports
from tuf.api.metadata import SPECIFICATION_VERSION, Root, Snapshot, Targets, Timestamp

# Local imports


# copied from python-tuf basic_repo.py
SPEC_VERSION = ".".join(SPECIFICATION_VERSION)

_NOT_FOUND = object()

# per-role settings (key names, thresholds, expiration days), keyed by top-level
# role name: root, targets, snapshot, timestamp

_ROOT_METADATA = "root metadata"
_TARGETS_METADATA = "targets metadata"

DEFAULT_REPO_DIR_NAME = "repository"
DEFAULT_KEYS_DIR_NAME = "keystore"
DEFAULT_META_DIR_NAME = "metadata"
DEFAULT_TARGETS_DIR_NAME = "targets"
DEFAULT_KEY_MAP: RolesDict[list[str]] = {
    "root": ["root"],
    "targets": ["targets"],
    "snapshot": ["snapshot"],
    "timestamp": ["timestamp"],
}
DEFAULT_EXPIRATION_DAYS: RolesDict[int] = {
    "root": 365,
    "targets": 7,
    "snapshot": 7,
    "timestamp": 1,
}
DEFAULT_THRESHOLDS: RolesDict[int] = {
    "root": 1,
    "targets": 1,
    "snapshot": 1,
    "timestamp": 1,
}
SUFFIX_JSON = ".json"
SUFFIX_PUB = ".pub"
FILENAME_ROOT = Root.type + SUFFIX_JSON
FILENAME_TARGETS = Targets.type + SUFFIX_JSON
FILENAME_SNAPSHOT = Snapshot.type + SUFFIX_JSON
FILENAME_TIMESTAMP = Timestamp.type + SUFFIX_JSON
