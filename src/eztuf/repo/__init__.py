# ///////////////////////////////////////////////////////////////
# EZTUF - Repository tools (keys, roles, repository)
# Project: eztuf
# ///////////////////////////////////////////////////////////////

"""
Repository tools: key files, role metadata and the Repository facade.

Based on the python-tuf repository example:
https://github.com/theupdateframework/python-tuf/blob/develop/examples/repo_example/basic_repo.py
"""

# ///////////////////////////////////////////////////////////////
# IMPORTS
# ///////////////////////////////////////////////////////////////
# Standard library imports
import ast
import getpass
import importlib.util
import inspect
import json
import logging
import os
import pathlib
import shutil
import sys
import tarfile
import tempfile
from collections.abc import Iterable
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from importlib.machinery import ModuleSpec
from typing import Any

# Third-party imports
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    BestAvailableEncryption,
    Encoding,
    NoEncryption,
    PrivateFormat,
    load_pem_private_key,
)
from securesystemslib.signer import CryptoSigner, SSlibKey
from tuf.api.metadata import (
    SPECIFICATION_VERSION,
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
from eztuf.common import (
    KEY_REQUIRED,
    SUFFIX_PATCH,
    CustomMetadataDict,
    Patcher,
    TargetMeta,
)

# ///////////////////////////////////////////////////////////////
# CONSTANTS
# ///////////////////////////////////////////////////////////////

logger = logging.getLogger(__name__)

# copied from python-tuf basic_repo.py
SPEC_VERSION = ".".join(SPECIFICATION_VERSION)

_NOT_FOUND = object()

# per-role settings (key names, thresholds, expiration days), keyed by top-level
# role name: root, targets, snapshot, timestamp
RolesDict = dict[str, Any]

_ROOT_METADATA = "root metadata"
_TARGETS_METADATA = "targets metadata"

DEFAULT_REPO_DIR_NAME = "repository"
DEFAULT_KEYS_DIR_NAME = "keystore"
DEFAULT_META_DIR_NAME = "metadata"
DEFAULT_TARGETS_DIR_NAME = "targets"
DEFAULT_KEY_MAP: RolesDict = {key: [key] for key in TOP_LEVEL_ROLE_NAMES}
DEFAULT_EXPIRATION_DAYS: RolesDict = {
    "root": 365,
    "targets": 7,
    "snapshot": 7,
    "timestamp": 1,
}
DEFAULT_THRESHOLDS: RolesDict = {"root": 1, "targets": 1, "snapshot": 1, "timestamp": 1}
SUFFIX_JSON = ".json"
SUFFIX_PUB = ".pub"
FILENAME_ROOT = Root.type + SUFFIX_JSON
FILENAME_TARGETS = Targets.type + SUFFIX_JSON
FILENAME_SNAPSHOT = Snapshot.type + SUFFIX_JSON
FILENAME_TIMESTAMP = Timestamp.type + SUFFIX_JSON


# ///////////////////////////////////////////////////////////////
# CLASSES
# ///////////////////////////////////////////////////////////////


class Base:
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


def _write_private_key(
    path: pathlib.Path, content: bytes, *, overwrite: bool = False
) -> None:
    if overwrite:
        descriptor, name = tempfile.mkstemp(dir=path.parent, prefix=".eztuf-key-")
        temporary = pathlib.Path(name)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(content)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    else:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)


class Keys(Base):
    """
    Key files of a repository: public keys per role, and key pair creation.

    See the key files page of the documentation for the file format.
    """

    # ///////////////////////////////////////////////////////////////
    # INIT
    # ///////////////////////////////////////////////////////////////

    filename_pattern = "{key_name}"

    def __init__(
        self,
        dir_path: pathlib.Path | str | None = None,
        encrypted: list[str] | None = None,
        key_map: RolesDict | None = None,
        thresholds: RolesDict | None = None,
    ):
        if dir_path is None:
            dir_path = pathlib.Path.cwd() / DEFAULT_KEYS_DIR_NAME
        super().__init__(dir_path=dir_path)
        if encrypted is None:
            encrypted = []
        if key_map is None:
            key_map = deepcopy(DEFAULT_KEY_MAP)
        if thresholds is None:
            thresholds = DEFAULT_THRESHOLDS.copy()
        self.encrypted = encrypted
        self.key_map = key_map
        self.thresholds = thresholds
        # top-level roles
        self.root: list[SSlibKey] = []
        self.targets: list[SSlibKey] = []
        self.snapshot: list[SSlibKey] = []
        self.timestamp: list[SSlibKey] = []
        # import public keys from dir_path, if it exists
        self.import_all_public_keys()

    # ///////////////////////////////////////////////////////////////
    # PUBLIC METHODS
    # ///////////////////////////////////////////////////////////////

    def import_all_public_keys(self):
        for role_name, key_list in self.key_map.items():
            for key_name in key_list:
                self.import_public_key(role_name=role_name, key_name=key_name)

    def import_public_key(self, role_name: str, key_name: str | None = None):
        """Import public key for specified role."""
        if key_name is None:
            key_name = role_name
        public_key_path = self.public_key_path(key_name=key_name)
        if public_key_path.exists():
            public_key = read_public_key(public_key_path)
            getattr(self, role_name).append(public_key)
            logger.debug(f"public key imported: {public_key_path}")
        else:
            logger.debug(f"file does not exist: {public_key_path}")

    def create(self):
        """Create the key pairs of all keys in the key map."""
        all_key_names = []
        for key_list in self.key_map.values():
            all_key_names.extend(key_list)
        unique_key_names = set(all_key_names)
        logger.debug(f"creating key-pairs: {unique_key_names}")
        for key_name in unique_key_names:
            default_private_key_path = self.private_key_path(key_name=key_name)
            self.create_key_pair(
                private_key_path=default_private_key_path,
                encrypted=key_name in self.encrypted,
            )
        # import the newly created public keys
        self.import_all_public_keys()

    @staticmethod
    def create_key_pair(
        private_key_path: pathlib.Path, encrypted: bool
    ) -> pathlib.Path:
        """
        Create an Ed25519 key pair and return the path of the public key file.

        If `encrypted`, a password is asked for (an empty one leaves the key
        unencrypted). An existing key pair is only overwritten after
        confirmation.
        """
        public_key_path = private_key_path.with_suffix(SUFFIX_PUB)
        proceed = True
        if public_key_path.exists():
            logger.warning(f"Public key already exists: {public_key_path}")
            proceed = input("Overwrite key pair? [n]/y") == "y"
        if proceed:
            encryption = NoEncryption()
            if encrypted:
                logger.debug("set encryption password for private key")
                password = _prompt_new_password(private_key_path)
                if password:
                    encryption = BestAvailableEncryption(password.encode())
                else:
                    logger.warning(f"Private key not encrypted: {private_key_path}")
            private_key = Ed25519PrivateKey.generate()
            _write_private_key(
                private_key_path,
                private_key.private_bytes(
                    encoding=Encoding.PEM,
                    format=PrivateFormat.PKCS8,
                    encryption_algorithm=encryption,
                ),
                overwrite=public_key_path.exists(),
            )
            write_public_key(
                public_key=SSlibKey.from_crypto(private_key.public_key()),
                file_path=public_key_path,
            )
            logger.info(f"key-pair created: {private_key_path}, {public_key_path}")
        return public_key_path

    def private_key_path(self, key_name: str) -> pathlib.Path:
        return self.dir_path / self.filename_pattern.format(key_name=key_name)

    def public_key_path(self, key_name: str) -> pathlib.Path:
        return self.private_key_path(key_name=key_name).with_suffix(SUFFIX_PUB)

    def public(self):
        # return a dict that maps key ids to *public* key objects
        return {
            public_key.keyid: public_key
            for attr_name, public_keys in vars(self).items()
            if attr_name in TOP_LEVEL_ROLE_NAMES
            for public_key in public_keys
        }

    def roles(self):
        # return a dict that maps role names to key ids and key thresholds
        roles_map = {}
        for role_name in TOP_LEVEL_ROLE_NAMES:
            public_keys = getattr(self, role_name)
            role_keys = None
            if public_keys:
                unique_key_ids = list({key.keyid for key in public_keys})
                role_keys = Role(
                    keyids=unique_key_ids, threshold=self.thresholds[role_name]
                )
            roles_map[role_name] = role_keys
        return roles_map

    def find_public_key(self, key_name: str) -> pathlib.Path | None:
        """Return the path to the public key file, if it exists in the keystore."""
        public_key_path = self.public_key_path(key_name=key_name)
        return public_key_path if public_key_path.exists() else None

    @classmethod
    def find_private_key(
        cls, key_name: str, key_dirs: list[pathlib.Path | str]
    ) -> pathlib.Path | None:
        """
        Recursively search key_dirs for a private key with specified key_name

        returns path to first matching file (or None)
        """
        private_key_filename = cls.filename_pattern.format(key_name=key_name)
        for key_dir in key_dirs:
            key_dir = pathlib.Path(key_dir)  # ensure Path
            for path in key_dir.iterdir():
                if path.is_file() and path.name == private_key_filename:
                    # base case
                    return path
                elif path.is_dir():
                    # recursive case
                    private_key_path = cls.find_private_key(
                        key_name=key_name, key_dirs=[path]
                    )
                    if private_key_path:
                        return private_key_path


class Roles(Base):
    """Metadata of the top-level TUF roles: create, modify, sign and save."""

    # ///////////////////////////////////////////////////////////////
    # INIT
    # ///////////////////////////////////////////////////////////////

    filename_pattern = "{version}{role_name}{suffix}"

    def __init__(self, dir_path: pathlib.Path | str | None = None):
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
        super().__init__(dir_path=dir_path)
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

    def initialize(self, keys: Keys, expiration_days: RolesDict | None = None):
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
                    roles=keys.roles(),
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
    ):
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

    def add_public_key(self, role_name: str, public_key_path: pathlib.Path | str):
        """Import a public key from file and add it to the specified role."""
        # based on python-tuf basic_repo.py
        root = _require(self.root, _ROOT_METADATA)
        root.signed.add_key(role=role_name, key=read_public_key(public_key_path))

    def set_signature_threshold(self, role_name: str, threshold: int):
        _require(self.root, _ROOT_METADATA).signed.roles[
            role_name
        ].threshold = threshold

    def set_expiration_date(self, role_name: str, days: int):
        role = getattr(self, role_name)
        if hasattr(role, "signed"):
            role.signed.expires = in_(days)

    def sign_role(
        self,
        role_name: str,
        private_key_path: pathlib.Path | str,
        public_key_path: pathlib.Path | str | None = None,
    ):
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
        signer = load_signer(private_key_path=private_key_path, public_key=public_key)
        getattr(self, role_name).sign(signer, append=True)

    def file_path(self, role_name: str, version: int | None = None):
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

    def file_exists(self, role_name: str):
        """
        Return True if any metadata file exists for the specified role,
        ignoring any versions in the filename.
        """
        return any(
            path.exists()
            for path in self.dir_path.iterdir()
            if path.is_file() and role_name in path.name
        )

    def persist_role(self, role_name: str):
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

    def _import_roles(self, role_names: Iterable[str]):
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


class Repository:
    """High-level tools for repository management."""

    # ///////////////////////////////////////////////////////////////
    # INIT
    # ///////////////////////////////////////////////////////////////

    config_filename = ".tufup-repo-config"

    def __init__(
        self,
        app_name: str,
        app_version_attr: str | None = None,
        repo_dir: pathlib.Path | str | None = None,
        keys_dir: pathlib.Path | str | None = None,
        key_map: RolesDict | None = None,
        encrypted_keys: list[str] | None = None,
        expiration_days: RolesDict | None = None,
        thresholds: RolesDict | None = None,
    ):
        if repo_dir is None:
            repo_dir = DEFAULT_REPO_DIR_NAME
        if keys_dir is None:
            keys_dir = DEFAULT_KEYS_DIR_NAME
        if key_map is None:
            key_map = deepcopy(DEFAULT_KEY_MAP)
        if encrypted_keys is None:
            encrypted_keys = []
        if expiration_days is None:
            expiration_days = DEFAULT_EXPIRATION_DAYS.copy()
        if thresholds is None:
            thresholds = DEFAULT_THRESHOLDS.copy()
        self.app_name = app_name
        self.app_version_attr = app_version_attr
        # force path object and resolve, in case of relative paths
        self.repo_dir = pathlib.Path(repo_dir).resolve()
        self.keys_dir = pathlib.Path(keys_dir).resolve()
        self.key_map = key_map
        self.encrypted_keys = encrypted_keys
        self.expiration_days = expiration_days
        self.thresholds = thresholds
        # keys and roles
        self.keys: Keys | None = None
        self.roles: Roles | None = None
        self.revoked_key_names = []

    # ///////////////////////////////////////////////////////////////
    # PROPERTIES
    # ///////////////////////////////////////////////////////////////

    @property
    def config_dict(self):
        """Dict to be saved to configuration file."""
        # attributes matching __init__ arguments are stored as configuration
        config_items = inspect.signature(self.__init__).parameters.keys()
        return {item: getattr(self, item) for item in config_items}

    @property
    def metadata_dir(self) -> pathlib.Path:
        return self.repo_dir / DEFAULT_META_DIR_NAME

    @property
    def targets_dir(self) -> pathlib.Path:
        return self.repo_dir / DEFAULT_TARGETS_DIR_NAME

    @property
    def app_version(self) -> str:
        # read version from specified module attribute without importing
        version = ""
        if self.app_version_attr:
            version = str(_read_attr(self.app_version_attr))
        return version

    # ///////////////////////////////////////////////////////////////
    # PUBLIC METHODS
    # ///////////////////////////////////////////////////////////////

    @classmethod
    def get_config_file_path(cls) -> pathlib.Path:
        # config must be stored in current working directory
        return pathlib.Path.cwd() / cls.config_filename

    def save_config(self):
        """Save current configuration."""
        config_file_path = self.get_config_file_path()
        # make paths relative to current working directory (cwd),
        # if possible, otherwise keep absolute paths (see #50)
        # (note, to avoid confusion, using paths other than cwd is discouraged)
        # also enforce posix paths on windows (see #147)
        temp_config_dict = self.config_dict  # note self.config_dict is a property
        for key in ["repo_dir", "keys_dir"]:
            try:
                temp_config_dict[key] = (
                    temp_config_dict[key]
                    .relative_to(
                        # resolve() is necessary on windows, to handle "short"
                        # path components (a.k.a. "8.3 filename" or "8.3 alias"),
                        # which are truncated with a tilde,
                        # e.g. c:\Users\RUNNER~1\...
                        pathlib.Path.cwd().resolve()
                    )
                    .as_posix()
                )
            except ValueError:
                logger.warning(
                    f"Saving *absolute* path to config, because the path"
                    f" ({temp_config_dict[key]}) is not relative to cwd"
                    f" ({pathlib.Path.cwd()})"
                )
                temp_config_dict[key] = temp_config_dict[key].as_posix()
        # write file
        config_file_path.write_text(
            data=json.dumps(temp_config_dict, default=str, sort_keys=True, indent=4),
            encoding="utf-8",
        )

    @classmethod
    def load_config(cls) -> dict:
        """Load configuration dict from file."""
        file_path = cls.get_config_file_path()
        config_dict = {}
        try:
            config_dict = json.loads(file_path.read_text())
        except FileNotFoundError:
            logger.warning(f"config file not found: {file_path}")
        except json.JSONDecodeError:
            logger.warning(f"config file invalid: {file_path}")
        # enforce posix paths (for legacy windows configs loaded on linux, see #147)
        for key in ["repo_dir", "keys_dir"]:
            value = config_dict.get(key)
            if value:
                # interpret the value as a windows path (\\ or /) then enforce posix (/)
                config_dict[key] = pathlib.PureWindowsPath(value).as_posix()
        return config_dict

    @classmethod
    def from_config(cls):
        """Create Repository instance from configuration file."""
        instance = cls(**cls.load_config())
        instance._load_keys_and_roles(create_keys=False)
        return instance

    def initialize(self, extra_key_dirs: list[pathlib.Path] | None = None):
        """
        Initialize (or update) the local repository.

        This includes:

        - create directories if they do not exist
        - import public keys from existing files, or create new key pairs
        - import roles from existing metadata files
        - create root metadata file if it does not exist

        Safe to call for existing keys and roles.
        """
        extra_key_dirs = extra_key_dirs or []

        # Ensure dirs exist
        for path in [self.keys_dir, self.metadata_dir, self.targets_dir]:
            path.mkdir(parents=True, exist_ok=True)

        # Load keys and roles
        self._load_keys_and_roles(create_keys=True)

        # Publish root metadata (save 1.root.json and copy to root.json)
        if not self._loaded_roles.file_path("root").exists():
            self.publish_changes(private_key_dirs=[self.keys_dir, *extra_key_dirs])

    def refresh_expiration_date(self, role_name: str, days: int | None = None):
        """
        Set the expiration date of a role, `days` from now.

        Without `days`, the configured expiration delay of the role is used.
        Note the changes are not published yet: call publish_changes() for that.
        """
        expiration_days: int = self.expiration_days[role_name] if days is None else days
        self._loaded_roles.set_expiration_date(
            role_name=role_name, days=expiration_days
        )

    def replace_key(
        self,
        old_key_name: str,
        new_public_key_path: pathlib.Path | str,
        new_private_key_encrypted: bool,
    ):
        """
        Replace an existing key by a new one, e.g. after a key compromise.

        Note the changes are not published yet: call publish_changes() for that.
        """
        self.revoked_key_names = []
        # Load old public key from file to obtain its key_id
        public_key_path = self._loaded_keys.public_key_path(key_name=old_key_name)
        old_key_id = read_public_key(public_key_path).keyid
        # Get new key name from public key path
        new_public_key_path = pathlib.Path(new_public_key_path)  # force path
        # A key may be used for multiple roles, so we check the key id for
        # all roles.
        for role_name in TOP_LEVEL_ROLE_NAMES:
            try:
                # remove old key_id from roles dict, if found, and remove key
                # from keys dict if it is no longer used by any roles
                root = _require(self._loaded_roles.root, _ROOT_METADATA)
                root.signed.revoke_key(role=role_name, keyid=old_key_id)
                # move old key name from key_map to revoked_key_map
                self.key_map[role_name].remove(old_key_name)
                # to ensure continuity, changes to root must be signed both
                # with the new key and the old key (in addition to unmodified
                # keys), so we keep track of revoked keys until signed
                self.revoked_key_names.append(old_key_name)
                logger.debug(f"Key revoked for {role_name}: {old_key_name}")
            except ValueError:
                logger.debug(f"{role_name} does not have key {old_key_name}")
            else:
                # add new key_id
                self.add_key(
                    role_name=role_name,
                    public_key_path=new_public_key_path,
                    encrypted=new_private_key_encrypted,
                )

    def add_key(
        self,
        role_name: str,
        public_key_path: pathlib.Path | str,
        encrypted: bool,
    ):
        """
        Register a new public key for the specified role.

        Note the changes are not published yet: call publish_changes() for that.
        """
        public_key_path = pathlib.Path(public_key_path)
        # add new key to metadata
        self._loaded_roles.add_public_key(
            role_name=role_name, public_key_path=public_key_path
        )
        # add new key to key map
        key_name = public_key_path.with_suffix("").name
        if key_name not in self.key_map[role_name]:
            self.key_map[role_name].append(key_name)
        # add new key to encrypted keys if necessary
        already_present = key_name in self.encrypted_keys
        if encrypted and not already_present:
            self.encrypted_keys.append(key_name)

    def add_bundle(
        self,
        new_bundle_dir: pathlib.Path | str,
        new_version: str | None = None,
        skip_patch: bool = False,
        custom_metadata: dict | None = None,  # archive only
        required: bool = False,
    ):
        """
        Adds a new application bundle to the local repository.

        An archive file is created from the app bundle, and this file is
        added to the tuf repository. If a previous archive version is found,
        a patch file is also created and added to the repository, unless
        `skip_patch` is True.

        Optional `custom_metadata` can be specified as a dictionary.

        If `required=True` (default is `False`), this release will always be
        installed, even if newer releases are available. For example, suppose
        an app is running at version 1.0, and version 2.0 is required, but version
        3.0 is also available, then tufup will first update to version 2.0,
        before updating to 3.0 on the next run.

        Note the changes are not published yet: call `publish_changes()` for
        that.
        """
        # enforce path object
        new_bundle_dir = pathlib.Path(new_bundle_dir)
        # determine new version
        if new_version is None:
            # todo: should we check for a valid version string?
            new_version = self.app_version
        # create archive from latest app bundle
        logger.info(f"Creating new archive from bundle: {new_bundle_dir}")
        new_archive = make_gztar_archive(
            src_dir=new_bundle_dir,
            dst_dir=self.targets_dir,
            app_name=self.app_name,
            version=new_version,
        )
        logger.info(f"Archive ready: {new_archive}")
        # check latest archive before registering the new one
        latest_archive = self._loaded_roles.get_latest_archive()
        if not latest_archive or latest_archive < new_archive:
            # register new archive
            self._loaded_roles.add_or_update_target(
                local_path=new_archive.path,
                # separate user-specified metadata from tufup-internal metadata
                custom={"user": custom_metadata, "tufup": {KEY_REQUIRED: required}},
            )
            # create patch, if possible, and register that too
            if latest_archive and not skip_patch:
                src_path = self.targets_dir / latest_archive.path
                dst_path = self.targets_dir / new_archive.path
                patch_path = dst_path.with_suffix("").with_suffix(SUFFIX_PATCH)
                # create patch
                dst_size_and_hash = Patcher.diff_and_hash(
                    src_path=src_path, dst_path=dst_path, patch_path=patch_path
                )
                # register patch (size and hash are used by the client to verify the
                # integrity of the patched archive)
                self._loaded_roles.add_or_update_target(
                    local_path=patch_path,
                    custom={"user": None, "tufup": dst_size_and_hash},
                )
        else:
            logger.warning(
                f"bundle not added: version {new_archive.version} must be greater than"
                f"that of latest archive ({latest_archive.version})"
            )

    def remove_latest_bundle(self):
        """
        Removes the *latest* app bundle from the local repository.

        This deletes the bundle's archive file and corresponding patch file
        from the targets directory, and updates the tuf repository metadata
        accordingly.

        Note the changes are not published yet: call publish_changes() for that
        """
        # Get latest archive
        latest_archive = self._loaded_roles.get_latest_archive()
        if latest_archive:
            # remove latest archive and corresponding patch
            archive_path = self.targets_dir / latest_archive.target_path_str
            patch_path = archive_path.with_suffix("").with_suffix(SUFFIX_PATCH)
            for target_path in [archive_path, patch_path]:
                removed = self._loaded_roles.remove_target(local_path=target_path)
                logger.info(
                    f"target {'removed' if removed else 'not found'}: {target_path}"
                )

    def publish_changes(self, private_key_dirs: list[pathlib.Path | str]):
        """
        Publish all modified roles. That is, if a role has changed w.r.t. to
        the version on disk:

        - update expiration date (if not yet updated)
        - bump version (if not yet bumped)
        - sign
        - save to disk

        If a role has not been modified, it is skipped.
        """
        # todo: implement custom Metadata subclass with extra methods:
        #  modified, set_expiration_date, sign, persist, etc. So we can do
        #  e.g role.set_expiration_date(days=1) instead of passing the
        #  role_name around
        for role_name in ["root", "targets", "snapshot", "timestamp"]:
            role = getattr(self._loaded_roles, role_name)
            # filename without version is always the latest version
            latest_file_path = self._loaded_roles.file_path(
                role_name=role_name, version=None
            )
            # if the file does not exist yet, the role is considered modified,
            # and we don't want to bump version and expiration date again
            modified = True
            expires_bumped = True
            version_bumped = True
            if latest_file_path.exists():
                latest_role = Metadata.from_file(filename=str(latest_file_path))
                modified = role.signed != latest_role.signed
                expires_bumped = role.signed.expires != latest_role.signed.expires
                version_bumped = role.signed.version > latest_role.signed.version
            if modified:
                # set new expiration date
                if not expires_bumped:
                    self._loaded_roles.set_expiration_date(
                        role_name=role_name,
                        days=self.expiration_days[role_name],
                    )
                # bump version
                if not version_bumped:
                    role.signed.version += 1
                # sign metadata and persist changes
                role.signatures.clear()
                self.threshold_sign(
                    role_name=role_name, private_key_dirs=private_key_dirs
                )
                # update version in dependent metadata
                dependent = None
                if role_name == "root":
                    # Not all changes to root require a re-sign of the other
                    # metadata files (e.g. we could just add some additional
                    # valid keys). However, to be on the safe side,
                    # we'll force a re-sign cascade by bumping the targets
                    # version. Note this may cause a double version bump for
                    # targets, but that should not matter.
                    if self._loaded_roles.file_path(
                        role_name="targets", version=None
                    ).exists():
                        targets = _require(
                            self._loaded_roles.targets, _TARGETS_METADATA
                        )
                        targets.signed.version += 1
                elif role_name == "targets":
                    snapshot = _require(
                        self._loaded_roles.snapshot, "snapshot metadata"
                    )
                    dependent = snapshot.signed.meta[FILENAME_TARGETS]
                elif role_name == "snapshot":
                    timestamp = _require(
                        self._loaded_roles.timestamp, "timestamp metadata"
                    )
                    dependent = timestamp.signed.snapshot_meta
                if dependent:
                    dependent.version = role.signed.version
                logger.info(f"Published changes for {role_name}.")
            else:
                logger.info(f"No changes detected for {role_name}.")
                # Check if signature count meets threshold
                root = _require(self._loaded_roles.root, _ROOT_METADATA)
                threshold = root.signed.roles[role_name].threshold
                if len(role.signatures) < threshold:
                    logger.info(f"{role_name} threshold not met. Trying to sign...")
                    signature_count = self.threshold_sign(
                        role_name=role_name, private_key_dirs=private_key_dirs
                    )
                    logger.info(f"Added {signature_count} signatures.")
        # update config if key_map has changed
        if self.config_dict != self.load_config():
            self.save_config()
            logger.info("Config file updated.")

    def threshold_sign(
        self,
        role_name: str,
        private_key_dirs: list[pathlib.Path | str],
    ) -> int:
        """
        Sign the metadata file for a specific role, and save changes to disk.

        Use this to sign and save without making any changes to the actual
        signed metadata.

        In case of root key rotation, both the old private key and the new
        private key are required.

        Returns the number of signatures created.
        """
        signature_count = 0
        # sign role with all required keys that can be found
        key_names = set(self.key_map.get(role_name, []))
        if role_name == "root":
            # set ensures uniqueness
            key_names = key_names.union(self.revoked_key_names)
        for key_name in key_names:
            private_key_path = self._loaded_keys.find_private_key(
                key_name=key_name, key_dirs=private_key_dirs
            )
            if private_key_path:
                self._loaded_roles.sign_role(
                    role_name=role_name,
                    private_key_path=private_key_path,
                    public_key_path=self._loaded_keys.find_public_key(
                        key_name=key_name
                    ),
                )
                signature_count += 1
                if key_name in self.revoked_key_names:
                    self.revoked_key_names.remove(key_name)
                    if key_name in self.encrypted_keys:
                        self.encrypted_keys.remove(key_name)
            else:
                logger.warning(f"Private key not found: {key_name}")
        if not signature_count:
            raise LookupError(f"No private keys found for {role_name}.")
        # save changes to disk
        self._loaded_roles.persist_role(role_name=role_name)
        return signature_count

    # ------------------------------------------------
    # PRIVATE METHODS
    # ------------------------------------------------

    @property
    def _loaded_keys(self) -> Keys:
        return _require(self.keys, "keys")

    @property
    def _loaded_roles(self) -> Roles:
        return _require(self.roles, "roles")

    def _load_keys_and_roles(self, create_keys: bool = False):
        # todo: make public, rename load_keys_and_metadata
        # todo: check import success (now says "metadata imported" even if files not found)
        if self.keys is None:
            logger.info("Importing public keys...")
            self.keys = Keys(
                dir_path=self.keys_dir,
                encrypted=self.encrypted_keys,
                key_map=self.key_map,
                thresholds=self.thresholds,
            )
            if create_keys:
                # safe to call if keys exist
                self.keys.create()
            logger.info("Public keys imported.")
        if self.roles is None:
            logger.info("Importing metadata...")
            self.roles = Roles(dir_path=self.metadata_dir)
            self.roles.initialize(keys=self.keys, expiration_days=self.expiration_days)
            logger.info("Metadata imported.")


# ///////////////////////////////////////////////////////////////
# FUNCTIONS
# ///////////////////////////////////////////////////////////////


# copied from python-tuf basic_repo.py
def in_(days: float) -> datetime:
    """Returns a timestamp for the specified number of days from now."""
    return datetime.now(UTC).replace(microsecond=0) + timedelta(days=days)


def make_gztar_archive(
    src_dir: pathlib.Path | str,
    dst_dir: pathlib.Path | str,
    app_name: str,
    version: str,
    tar_format: int = tarfile.PAX_FORMAT,
) -> TargetMeta:
    """
    Create a gzipped tar archive in the dst_dir, based on content of src_dir.

    The PAX_FORMAT is currently the default tar format [1] used by the tarfile
    module. For improved portability [2] and reproducibility [3], this can be changed
    e.g. to USTAR_FORMAT.

    [1]: https://www.gnu.org/software/tar/manual/html_node/Formats.html#Formats
    [2]: https://www.gnu.org/software/tar/manual/html_node/Portability.html#Portability
    [3]: https://www.gnu.org/software/tar/manual/html_node/Reproducibility.html#Reproducibility
    """
    # ensure paths
    src_dir = pathlib.Path(src_dir)
    dst_dir = pathlib.Path(dst_dir)
    # compose archive path and check existence
    archive_filename = TargetMeta.compose_filename(
        name=app_name, version=version, is_archive=True
    )
    archive_path = dst_dir / archive_filename
    if (
        archive_path.exists()
        and input(f"Found existing archive: {archive_path}.\nOverwrite? [n]/y") != "y"
    ):
        print("Using existing archive.")
        return TargetMeta(archive_path)
    # Make gzipped tar archive. Note that TarFile.add() sorts members by filename, see:
    # https://github.com/python/cpython/blob/64c9fcc8930f927f5fa903b9d6d442af85a101d1/Lib/tarfile.py#L2162
    with tarfile.open(archive_path, mode="w:gz", format=tar_format) as tar:
        # the filter arg could be used in future versions to modify the tarinfo objects
        tar.add(name=src_dir, arcname=".", recursive=True, filter=None)
    return TargetMeta(target_path=archive_path)


def write_public_key(public_key: SSlibKey, file_path: pathlib.Path) -> None:
    """
    Write a public key file: the SSlibKey dict plus its "keyid".

    The key id is stored, not recomputed, so a key keeps the id under which
    root metadata lists it (key files converted from tufup have legacy ids).
    """
    key_dict = {"keyid": public_key.keyid, **public_key.to_dict()}
    file_path.write_text(json.dumps(key_dict, indent=1, sort_keys=True))


def read_public_key(file_path: pathlib.Path | str) -> SSlibKey:
    """Read a public key file written by write_public_key()."""
    key_dict = json.loads(pathlib.Path(file_path).read_text())
    return SSlibKey.from_dict(key_dict.pop("keyid"), key_dict)


def load_signer(
    private_key_path: pathlib.Path | str, public_key: SSlibKey | None = None
) -> CryptoSigner:
    """
    Load a PEM (PKCS#8) private key file as a CryptoSigner.

    The password is prompted for only if the key turns out to be encrypted.
    Pass the matching public key to keep its key id; without it, the default
    key id is derived from the private key.
    """
    private_key_path = pathlib.Path(private_key_path)
    private_pem = private_key_path.read_bytes()
    try:
        private_key = load_pem_private_key(private_pem, password=None)
    except TypeError:
        # raised by cryptography if the key is encrypted and no password given
        logger.debug(f"private key is encrypted: {private_key_path}")
        password = getpass.getpass(
            f"Enter password to decrypt private key file '{private_key_path}': "
        )
        private_key = load_pem_private_key(private_pem, password=password.encode())
    derived_key = SSlibKey.from_crypto(private_key.public_key())
    if public_key is None:
        public_key = derived_key
    elif (public_key.keytype, public_key.scheme, public_key.keyval) != (
        derived_key.keytype,
        derived_key.scheme,
        derived_key.keyval,
    ):
        raise ValueError(f"public key does not match private key {private_key_path}")
    return CryptoSigner(private_key, public_key)


# ------------------------------------------------
# PRIVATE HELPERS
# ------------------------------------------------


def _find_module_spec(module_name: str, root_dir: pathlib.Path) -> ModuleSpec:
    """Find a module in root_dir, or else on sys.path."""
    path_start = root_dir.joinpath(*module_name.split("."))
    candidates = [
        path_start.with_name(path_start.name + ".py"),
        path_start / "__init__.py",
    ]
    module_path = next((path for path in candidates if path.is_file()), None)
    spec = None
    if module_path is not None:
        spec = importlib.util.spec_from_file_location(module_name, module_path)
    spec = spec or importlib.util.find_spec(module_name)
    if spec is None:
        raise ModuleNotFoundError(module_name)
    return spec


def _find_literal_assignment(source_path: pathlib.Path, name: str) -> Any:
    """
    Return the literal value assigned to name at the top level of a module
    source, or _NOT_FOUND if there is none or the value is not a literal.
    """
    tree = ast.parse(source_path.read_bytes())
    for statement in tree.body:
        if isinstance(statement, ast.Assign):
            targets, value = statement.targets, statement.value
        elif isinstance(statement, ast.AnnAssign) and statement.value:
            targets, value = [statement.target], statement.value
        else:
            continue
        if any(isinstance(t, ast.Name) and t.id == name for t in targets):
            try:
                return ast.literal_eval(value)
            except (ValueError, TypeError, SyntaxError):
                return _NOT_FOUND  # not a literal: fall back to import
    return _NOT_FOUND


def _read_attr(attr_desc: str, root_dir: pathlib.Path | None = None) -> Any:
    """
    Read a module attribute, e.g. "my_app.__version__", without importing the
    module if possible.

    Same lookup as ``setuptools.config.expand.read_attr``, which tufup used: the
    module is searched in root_dir (default: cwd), then on sys.path, and its
    source is parsed for a literal assignment to the attribute. The module is
    imported only when that fails.
    """
    module_name, _, attr_name = attr_desc.rpartition(".")
    module_name = module_name or "__init__"
    spec = _find_module_spec(module_name, root_dir or pathlib.Path.cwd())
    if spec.origin and spec.origin.endswith(".py"):
        value = _find_literal_assignment(pathlib.Path(spec.origin), attr_name)
        if value is not _NOT_FOUND:
            return value
    # import the module
    module = sys.modules.get(module_name)
    if module is None:
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        if spec.loader is None:
            raise ImportError(f"no loader for module {module_name}")
        spec.loader.exec_module(module)
    return getattr(module, attr_name)


def _require[T](value: T | None, name: str) -> T:
    """Return value, or raise if it has not been loaded yet."""
    if value is None:
        raise RuntimeError(f"{name} not loaded")
    return value


def _prompt_new_password(private_key_path: pathlib.Path) -> str:
    while True:
        password = getpass.getpass(
            f"Enter password to encrypt private key file '{private_key_path}' "
            "(leave empty if key should not be encrypted): "
        )
        if password == getpass.getpass("Confirm password: "):
            return password
        print("Passwords do not match, try again.")


# ///////////////////////////////////////////////////////////////
# PUBLIC API
# ///////////////////////////////////////////////////////////////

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
    "TOP_LEVEL_ROLE_NAMES",
    "write_public_key",
]
