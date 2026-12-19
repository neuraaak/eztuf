"""Repository internals, ported from tufup 0.9.0 (MIT, Dennis)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable
    from typing import Any

    from eztuf.common import CustomMetadataDict
    from eztuf.repo._keys import Keys
    from eztuf.repo._types import RolesDict


import logging
import pathlib
import shutil
from datetime import UTC, datetime, timedelta
from typing import cast

# Third-party imports
from tuf.api.metadata import (
    TOP_LEVEL_ROLE_NAMES,
    Metadata,
    MetaFile,
    Role,
    Root,
    Snapshot,
    TargetFile,
    Targets,
    Timestamp,
)
from tuf.api.serialization.json import JSONSerializer

# Local imports
from eztuf.common import TargetMeta
from eztuf.repo._base import _Base, _require
from eztuf.repo._keys import load_signer, read_public_key
from eztuf.repo._types import (
    _ROOT_METADATA,
    _TARGETS_METADATA,
    DEFAULT_EXPIRATION_DAYS,
    DEFAULT_META_DIR_NAME,
    FILENAME_TARGETS,
    SPEC_VERSION,
    SUFFIX_JSON,
)

logger = logging.getLogger(__name__)


class Roles(_Base):
    """Metadata of the top-level TUF roles: create, modify, sign and save."""

    # ///////////////////////////////////////////////////////////////
    # INIT
    # ///////////////////////////////////////////////////////////////

    filename_pattern = "{version}{role_name}{suffix}"

    def __init__(
        self, dir_path: pathlib.Path | str | None = None, *, create_dirs: bool = False
    ) -> None:
        """
        TUF roles

        - root metadata tells us:
            + all the known keys (key id and public key value)
            + which keys belong to each role
            + how many signatures are needed for each role
        - targets metadata tells us:
            + which target files are available (filename, size, hash)
        - snapshots metatadata tells us:
            + which version of the targets-metadata file to expect
        - timestamp metadata tells us:
            + which version of the snapshot-metadata file to expect

        """
        if dir_path is None:
            dir_path = pathlib.Path.cwd() / DEFAULT_META_DIR_NAME
        super().__init__(dir_path=dir_path, create_dirs=create_dirs)
        # top-level roles
        self.root: Metadata[Root] | None = None
        self.targets: Metadata[Targets] | None = None
        self.snapshot: Metadata[Snapshot] | None = None
        self.timestamp: Metadata[Timestamp] | None = None
        # import roles from dir_path, if it exists
        self._import_roles(role_names=TOP_LEVEL_ROLE_NAMES)

    # ///////////////////////////////////////////////////////////////
    # PUBLIC METHODS
    # ///////////////////////////////////////////////////////////////

    def initialize(
        self, keys: Keys, expiration_days: RolesDict[int] | dict[str, int] | None = None
    ) -> None:
        if expiration_days is None:
            expiration_days = DEFAULT_EXPIRATION_DAYS.copy()
        # based on python-tuf basic_repo.py
        common_kwargs: dict[str, Any] = {"version": 1, "spec_version": SPEC_VERSION}
        # intialize each role only if there is no role yet
        if self.root is None:
            self.root = Metadata(
                signed=Root(
                    **common_kwargs,
                    expires=in_(expiration_days["root"]),
                    keys=keys.public(),
                    # Keep the inherited in-memory skeleton before keys are added;
                    # complete role entries are required when metadata is signed.
                    roles=cast(dict[str, Role], keys.roles()),
                    # repo is relatively static, no need for consistent snapshots
                    consistent_snapshot=False,
                ),
                signatures={},
            )
        if self.targets is None:
            self.targets = Metadata(
                signed=Targets(
                    **common_kwargs,
                    expires=in_(expiration_days["targets"]),
                    targets={},
                ),
                signatures={},
            )
        if self.snapshot is None:
            self.snapshot = Metadata(
                signed=Snapshot(
                    **common_kwargs,
                    expires=in_(expiration_days["snapshot"]),
                    meta={FILENAME_TARGETS: MetaFile(version=1)},
                ),
                signatures={},
            )
        if self.timestamp is None:
            self.timestamp = Metadata(
                signed=Timestamp(
                    **common_kwargs,
                    expires=in_(expiration_days["timestamp"]),
                    snapshot_meta=MetaFile(version=1),
                ),
                signatures={},
            )

    def add_or_update_target(
        self,
        local_path: pathlib.Path | str,
        url_path_segments: list[str] | None = None,
        custom: CustomMetadataDict | None = None,
    ) -> None:
        # based on python-tuf basic_repo.py
        local_path = pathlib.Path(local_path)
        # build url path
        url_path_segments = url_path_segments or []
        url_path_segments.append(local_path.name)
        url_path = "/".join(url_path_segments)
        # create targetfile instance
        target_file_info = TargetFile.from_file(
            target_file_path=url_path, local_path=str(local_path)
        )
        if custom:
            # todo: handle creation of patch metadata here?
            # todo: should we verify that custom is a dict?
            target_file_info.unrecognized_fields["custom"] = custom
        targets = _require(self.targets, _TARGETS_METADATA)
        targets.signed.targets[url_path] = target_file_info

    def remove_target(self, local_path: pathlib.Path | str) -> bool:
        local_path = pathlib.Path(local_path)
        removed = False
        targets_dict = _require(self.targets, _TARGETS_METADATA).signed.targets
        for target_url in targets_dict:
            # assume target filenames only occur once
            if target_url.endswith(local_path.name):
                removed = targets_dict.pop(target_url, None) is not None
                break
        if removed:
            local_path.unlink()
        return removed

    def add_public_key(
        self, role_name: str, public_key_path: pathlib.Path | str
    ) -> None:
        """Import a public key from file and add it to the specified role."""
        # based on python-tuf basic_repo.py
        root = _require(self.root, _ROOT_METADATA)
        root.signed.add_key(role=role_name, key=read_public_key(public_key_path))

    def set_signature_threshold(self, role_name: str, threshold: int) -> None:
        _require(self.root, _ROOT_METADATA).signed.roles[
            role_name
        ].threshold = threshold

    def set_expiration_date(self, role_name: str, days: int) -> None:
        role = getattr(self, role_name)
        if hasattr(role, "signed"):
            role.signed.expires = in_(days)

    def sign_role(
        self,
        role_name: str,
        private_key_path: pathlib.Path | str,
        public_key_path: pathlib.Path | str | None = None,
        *,
        password: str | None = None,
    ) -> None:
        """
        Sign role using specified private key.

        We sign off on the role.signed part, and the signature is added to
        the role.signatures list.

        The signature carries the key id from public_key_path, if specified,
        otherwise the default key id derived from the private key.
        """
        # based on python-tuf basic_repo.py
        public_key = None
        if public_key_path is not None:
            public_key = read_public_key(public_key_path)
        signer = load_signer(
            private_key_path=private_key_path, public_key=public_key, password=password
        )
        getattr(self, role_name).sign(signer, append=True)

    def file_path(self, role_name: str, version: int | None = None) -> pathlib.Path:
        version_str = ""
        if role_name == Root.type and version is not None:
            # "... all released versions of root metadata files MUST always
            # be provided so that outdated clients can update to the latest
            # available root."
            # https://theupdateframework.github.io/specification/latest/#writing-consistent-snapshots
            version_str = f"{version}."
        return self.dir_path / self.filename_pattern.format(
            version=version_str, role_name=role_name, suffix=SUFFIX_JSON
        )

    def file_exists(self, role_name: str) -> bool:
        """
        Return True if any metadata file exists for the specified role,
        ignoring any versions in the filename.
        """
        return any(
            path.exists()
            for path in self.dir_path.iterdir()
            if path.is_file() and role_name in path.name
        )

    def persist_role(self, role_name: str) -> None:
        """
        Save specified role to corresponding metadata file.

        In case of root, make sure "root.json" always represents the latest
        version (in addition to x.root.json).
        """
        # based on python-tuf basic_repo.py (but without consistent snapshots)
        role = getattr(self, role_name)
        file_path = self.file_path(role_name=role_name, version=role.signed.version)
        role.to_file(filename=str(file_path), serializer=JSONSerializer(compact=False))
        if role_name == Root.type:
            # Copy the latest root metadata to 'root.json' (without version),
            # to use as trusted root metadata for distribution with the
            # client. This is convenient, otherwise we would need to modify
            # the version in the filename every time root is updated.
            # Moreover, we can now easily access the latest root metadata,
            # without having to check the version in the filename.
            client_root_file_path = self.file_path(role_name=Root.type)
            client_root_file_path.unlink(missing_ok=True)
            shutil.copy(src=file_path, dst=client_root_file_path)

    def get_latest_archive(self) -> TargetMeta | None:
        """
        Returns TargetMeta for latest archive.

        Note that all pre-release versions are always included: On the repo
        side, there is no difference between final releases an pre-releases.
        Pre-release specifiers are only used on the Client side, to filter
        available updates).
        """
        # Note this is similar to the logic in Client._check_updates, but not
        # exactly the same. Merging the implementations would overcomplicate
        # things.
        latest_archive = None
        # sort by version
        signed_targets = self.targets.signed.targets if self.targets else {}
        targets = sorted(TargetMeta(key) for key in signed_targets)
        # extract only the archives
        archives = [target for target in targets if target.is_archive]
        if archives:
            latest_archive = archives[-1]
        return latest_archive

    # ------------------------------------------------
    # PRIVATE METHODS
    # ------------------------------------------------

    def _import_roles(self, role_names: Iterable[str]) -> None:
        """Import roles from metadata files."""
        file_paths = []
        if self.dir_path.exists():
            file_paths = [p for p in self.dir_path.iterdir() if p.is_file()]
        for role_name in role_names:
            # exclude (root) filenames starting with a version
            role_paths = [p for p in file_paths if p.name.startswith(role_name)]
            if role_paths:
                # there should be only one for each role
                setattr(self, role_name, Metadata.from_file(str(role_paths[0])))


def in_(days: float) -> datetime:
    """Returns a timestamp for the specified number of days from now."""
    return datetime.now(UTC).replace(microsecond=0) + timedelta(days=days)
