"""Repository internals, ported from tufup 0.9.0 (MIT, Dennis)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from securesystemslib.signer import Key

    from eztuf.repo._types import RolesDict
    from eztuf.types import PasswordProvider


import json
import logging
import os
import pathlib
import tempfile
from copy import deepcopy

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
from tuf.api.metadata import TOP_LEVEL_ROLE_NAMES, Role

# Local imports
from eztuf.repo._base import _Base
from eztuf.repo._types import (
    DEFAULT_KEY_MAP,
    DEFAULT_KEYS_DIR_NAME,
    DEFAULT_THRESHOLDS,
    SUFFIX_PUB,
)

logger = logging.getLogger(__name__)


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


class Keys(_Base):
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
        key_map: RolesDict[list[str]] | dict[str, list[str]] | None = None,
        thresholds: RolesDict[int] | dict[str, int] | None = None,
        *,
        create_dirs: bool = False,
    ) -> None:
        if dir_path is None:
            dir_path = pathlib.Path.cwd() / DEFAULT_KEYS_DIR_NAME
        super().__init__(dir_path=dir_path, create_dirs=create_dirs)
        if encrypted is None:
            encrypted = []
        if key_map is None:
            key_map = deepcopy(DEFAULT_KEY_MAP)
        if thresholds is None:
            thresholds = DEFAULT_THRESHOLDS.copy()
        self.encrypted = encrypted
        self.key_map: dict[str, list[str]] = {
            role: key_map[role] for role in ("root", "targets", "snapshot", "timestamp")
        }
        self.thresholds: dict[str, int] = {
            role: thresholds[role]
            for role in ("root", "targets", "snapshot", "timestamp")
        }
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

    def import_all_public_keys(self) -> None:
        for role_name, key_list in self.key_map.items():
            for key_name in key_list:
                self.import_public_key(role_name=role_name, key_name=key_name)

    def import_public_key(self, role_name: str, key_name: str | None = None) -> None:
        """Import public key for specified role."""
        if key_name is None:
            key_name = role_name
        public_key_path = self.public_key_path(key_name=key_name)
        if public_key_path.exists():
            public_key = read_public_key(public_key_path)
            getattr(self, role_name).append(public_key)
            logger.debug("public key imported: %s", public_key_path)
        else:
            logger.debug("file does not exist: %s", public_key_path)

    def create(self, password_provider: PasswordProvider | None = None) -> None:
        """Create the key pairs of all keys in the key map."""
        all_key_names = []
        for key_list in self.key_map.values():
            all_key_names.extend(key_list)
        unique_key_names = set(all_key_names)
        logger.debug("creating key-pairs: %s", unique_key_names)
        for key_name in unique_key_names:
            default_private_key_path = self.private_key_path(key_name=key_name)
            if (
                default_private_key_path.exists()
                and default_private_key_path.with_suffix(SUFFIX_PUB).exists()
            ):
                continue
            encrypted = key_name in self.encrypted
            self.create_key_pair(
                private_key_path=default_private_key_path,
                encrypted=encrypted,
                password=password_provider(default_private_key_path)
                if encrypted and password_provider
                else None,
            )
        # import the newly created public keys
        self.import_all_public_keys()

    @staticmethod
    def create_key_pair(
        private_key_path: pathlib.Path,
        encrypted: bool,
        *,
        password: str | None = None,
        overwrite: bool = False,
    ) -> pathlib.Path:
        """
        Create an Ed25519 key pair and return the path of the public key file.

        If `encrypted`, pass an explicit password (an empty string leaves the
        key unencrypted). Existing files require overwrite=True. Never prompts.
        """
        public_key_path = private_key_path.with_suffix(SUFFIX_PUB)
        if (private_key_path.exists() or public_key_path.exists()) and not overwrite:
            raise FileExistsError(f"Key pair already exists: {private_key_path}")
        if encrypted and password is None:
            raise ValueError(
                "An explicit password is required for encrypted key creation"
            )
        encryption = (
            BestAvailableEncryption(password.encode())
            if encrypted and password
            else NoEncryption()
        )
        private_key = Ed25519PrivateKey.generate()
        _write_private_key(
            private_key_path,
            private_key.private_bytes(
                encoding=Encoding.PEM,
                format=PrivateFormat.PKCS8,
                encryption_algorithm=encryption,
            ),
            overwrite=private_key_path.exists(),
        )
        write_public_key(
            public_key=SSlibKey.from_crypto(private_key.public_key()),
            file_path=public_key_path,
        )
        logger.info("key-pair created: %s, %s", private_key_path, public_key_path)
        return public_key_path

    def private_key_path(self, key_name: str) -> pathlib.Path:
        return self.dir_path / self.filename_pattern.format(key_name=key_name)

    def public_key_path(self, key_name: str) -> pathlib.Path:
        return self.private_key_path(key_name=key_name).with_suffix(SUFFIX_PUB)

    def public(self) -> dict[str, Key]:
        # return a dict that maps key ids to *public* key objects
        return {
            public_key.keyid: public_key
            for attr_name, public_keys in vars(self).items()
            if attr_name in TOP_LEVEL_ROLE_NAMES
            for public_key in public_keys
        }

    def roles(self) -> dict[str, Role | None]:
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
    private_key_path: pathlib.Path | str,
    public_key: SSlibKey | None = None,
    *,
    password: str | None = None,
) -> CryptoSigner:
    """
    Load a PEM (PKCS#8) private key file as a CryptoSigner.

    Supply password explicitly for encrypted files. No prompt is performed.
    Pass the matching public key to keep its key id; without it, the default
    key id is derived from the private key.
    """
    private_key_path = pathlib.Path(private_key_path)
    private_pem = private_key_path.read_bytes()
    private_key = load_pem_private_key(
        private_pem, password=password.encode() if password else None
    )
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
