"""Repository internals, ported from tufup 0.9.0 (MIT, Dennis)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing import Any, Self

    from eztuf.repo._types import RolesDict
    from eztuf.types import PasswordProvider


import inspect
import json
import logging
import pathlib
from copy import deepcopy

# Third-party imports
from tuf.api.metadata import TOP_LEVEL_ROLE_NAMES, Metadata

# Local imports
from eztuf.common import KEY_REQUIRED, SUFFIX_PATCH, Patcher
from eztuf.repo._archive import make_gztar_archive
from eztuf.repo._base import _require
from eztuf.repo._config import _read_attr, validate_config
from eztuf.repo._keys import Keys, read_public_key
from eztuf.repo._roles import Roles
from eztuf.repo._types import (
    _ROOT_METADATA,
    _TARGETS_METADATA,
    DEFAULT_EXPIRATION_DAYS,
    DEFAULT_KEY_MAP,
    DEFAULT_KEYS_DIR_NAME,
    DEFAULT_META_DIR_NAME,
    DEFAULT_REPO_DIR_NAME,
    DEFAULT_TARGETS_DIR_NAME,
    DEFAULT_THRESHOLDS,
    FILENAME_TARGETS,
)

logger = logging.getLogger(__name__)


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
        key_map: RolesDict[list[str]] | dict[str, list[str]] | None = None,
        encrypted_keys: list[str] | None = None,
        expiration_days: RolesDict[int] | dict[str, int] | None = None,
        thresholds: RolesDict[int] | dict[str, int] | None = None,
    ) -> None:
        validate_config(
            {
                "app_name": app_name,
                "app_version_attr": app_version_attr,
                "repo_dir": repo_dir,
                "keys_dir": keys_dir,
                "key_map": key_map,
                "encrypted_keys": encrypted_keys,
                "expiration_days": expiration_days,
                "thresholds": thresholds,
            }
        )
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
        self.key_map: dict[str, list[str]] = {
            role: key_map[role] for role in ("root", "targets", "snapshot", "timestamp")
        }
        self.encrypted_keys = encrypted_keys
        self.expiration_days: dict[str, int] = {
            role: expiration_days[role]
            for role in ("root", "targets", "snapshot", "timestamp")
        }
        self.thresholds: dict[str, int] = {
            role: thresholds[role]
            for role in ("root", "targets", "snapshot", "timestamp")
        }
        # keys and roles
        self.keys: Keys | None = None
        self.roles: Roles | None = None
        self.revoked_key_names = []

    # ///////////////////////////////////////////////////////////////
    # PROPERTIES
    # ///////////////////////////////////////////////////////////////

    @property
    def config_dict(self) -> dict[str, Any]:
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

    def _config_to_save(self) -> dict[str, Any]:
        """Return the configuration as it is written to the config file."""
        # make paths relative to current working directory (cwd),
        # if possible, otherwise keep absolute paths (see #50)
        # (note, to avoid confusion, using paths other than cwd is discouraged)
        # also enforce posix paths on windows (see #147)
        config = self.config_dict  # note self.config_dict is a property
        # resolve() is necessary on windows, to handle "short"
        # path components (a.k.a. "8.3 filename" or "8.3 alias"),
        # which are truncated with a tilde,
        # e.g. c:\Users\RUNNER~1\...
        cwd = pathlib.Path.cwd().resolve()
        for key in ["repo_dir", "keys_dir"]:
            path = config[key]
            if path.is_relative_to(cwd):
                path = path.relative_to(cwd)
            config[key] = path.as_posix()
        return config

    def save_config(self) -> None:
        """Save current configuration."""
        config = self._config_to_save()
        for key in ["repo_dir", "keys_dir"]:
            if pathlib.Path(config[key]).is_absolute():
                logger.warning(
                    "Saving *absolute* path to config, because the path (%s) is not relative to cwd (%s)",
                    config[key],
                    pathlib.Path.cwd(),
                )
        # write file
        self.get_config_file_path().write_text(
            data=json.dumps(config, default=str, sort_keys=True, indent=4),
            encoding="utf-8",
        )

    @classmethod
    def load_config(cls) -> dict:
        """Load configuration dict from file."""
        file_path = cls.get_config_file_path()
        config_dict = {}
        try:
            config_dict = json.loads(file_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            logger.warning("config file not found: %s", file_path)
            return {}
        except json.JSONDecodeError as error:
            raise ValueError(
                f"Invalid repository configuration in {file_path}: {error.msg}"
            ) from error
        validate_config(config_dict)
        # enforce posix paths (for legacy windows configs loaded on linux, see #147)
        for key in ["repo_dir", "keys_dir"]:
            value = config_dict.get(key)
            if value:
                # interpret the value as a windows path (\\ or /) then enforce posix (/)
                config_dict[key] = pathlib.PureWindowsPath(value).as_posix()
        return config_dict

    @classmethod
    def from_config(cls) -> Self:
        """Create Repository instance from configuration file."""
        config = cls.load_config()
        validate_config(config)
        instance = cls(**config)
        instance._load_keys_and_roles(create_keys=False)
        return instance

    def initialize(
        self,
        extra_key_dirs: list[pathlib.Path] | None = None,
        *,
        password_provider: PasswordProvider | None = None,
    ) -> None:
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
        self._load_keys_and_roles(create_keys=True, password_provider=password_provider)

        # Publish root metadata (save 1.root.json and copy to root.json)
        if not self._loaded_roles.file_path("root").exists():
            self.publish_changes(
                private_key_dirs=[self.keys_dir, *extra_key_dirs],
                password_provider=password_provider,
            )

    def refresh_expiration_date(self, role_name: str, days: int | None = None) -> None:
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
    ) -> None:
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
                logger.debug("Key revoked for %s: %s", role_name, old_key_name)
            except ValueError:
                logger.debug("%s does not have key %s", role_name, old_key_name)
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
    ) -> None:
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
        *,
        overwrite: bool = False,
    ) -> None:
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
        logger.info("Creating new archive from bundle: %s", new_bundle_dir)
        new_archive = make_gztar_archive(
            src_dir=new_bundle_dir,
            dst_dir=self.targets_dir,
            app_name=self.app_name,
            version=new_version,
            overwrite=overwrite,
        )
        logger.info("Archive ready: %s", new_archive)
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
                "bundle not added: version %s must be greater thanthat of latest archive (%s)",
                new_archive.version,
                latest_archive.version,
            )

    def remove_latest_bundle(self) -> None:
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
                    "target %s: %s", "removed" if removed else "not found", target_path
                )

    def publish_changes(
        self,
        private_key_dirs: list[pathlib.Path | str],
        *,
        password_provider: PasswordProvider | None = None,
    ) -> None:
        """
        Publish all modified roles. That is, if a role has changed w.r.t. to
        the version on disk:

        - update expiration date (if not yet updated)
        - bump version (if not yet bumped)
        - sign
        - save to disk

        If a role has not been modified, it is skipped.

        Raises ValueError, before any metadata is changed, if the config file
        on disk is invalid.
        """
        # reject an invalid config file before anything is signed or written
        saved_config = self.load_config()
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
                    role_name=role_name,
                    private_key_dirs=private_key_dirs,
                    password_provider=password_provider,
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
                logger.info("Published changes for %s.", role_name)
            else:
                logger.info("No changes detected for %s.", role_name)
                # Check if signature count meets threshold
                root = _require(self._loaded_roles.root, _ROOT_METADATA)
                threshold = root.signed.roles[role_name].threshold
                if len(role.signatures) < threshold:
                    logger.info("%s threshold not met. Trying to sign...", role_name)
                    signature_count = self.threshold_sign(
                        role_name=role_name,
                        private_key_dirs=private_key_dirs,
                        password_provider=password_provider,
                    )
                    logger.info("Added %s signatures.", signature_count)
        # update config if it has changed (e.g. key_map)
        if self._config_to_save() != saved_config:
            self.save_config()
            logger.info("Config file updated.")

    def threshold_sign(
        self,
        role_name: str,
        private_key_dirs: list[pathlib.Path | str],
        *,
        password_provider: PasswordProvider | None = None,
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
                    password=password_provider(private_key_path)
                    if password_provider
                    else None,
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
                logger.warning("Private key not found: %s", key_name)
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

    def _load_keys_and_roles(
        self,
        create_keys: bool = False,
        *,
        password_provider: PasswordProvider | None = None,
    ) -> None:
        # todo: make public, rename load_keys_and_metadata
        # todo: check import success (now says "metadata imported" even if files not found)
        if self.keys is None:
            logger.info("Importing public keys...")
            self.keys = Keys(
                dir_path=self.keys_dir,
                encrypted=self.encrypted_keys,
                key_map=self.key_map,
                thresholds=self.thresholds,
                create_dirs=create_keys,
            )
            if create_keys:
                # safe to call if keys exist
                self.keys.create(password_provider=password_provider)
            logger.info("Public keys imported.")
        if self.roles is None:
            logger.info("Importing metadata...")
            self.roles = Roles(dir_path=self.metadata_dir, create_dirs=create_keys)
            self.roles.initialize(keys=self.keys, expiration_days=self.expiration_days)
            logger.info("Metadata imported.")
