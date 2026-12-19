# ///////////////////////////////////////////////////////////////
# EZTUF - Migration of tufup key files
# Project: eztuf
# ///////////////////////////////////////////////////////////////

"""
One-time conversion of key files created by tufup.

tufup stored keys in the legacy securesystemslib format, which eztuf does not
read. This module converts those files to the eztuf format (see
docs/key-files.md), keeping the key IDs under which tufup's root metadata
lists the keys. It is the only place where eztuf reads the legacy format.

Legacy formats:

- public key: JSON dict with "keytype", "scheme", "keyid_hash_algorithms" and
  "keyval" {"public": <hex>}, without "keyid"
- unencrypted private key: the same dict plus "keyid" and
  "keyval" {"private": <hex>}
- encrypted private key: the private key dict as JSON, encrypted with
  AES-256-CTR under a PBKDF2-HMAC-SHA256 derived key, authenticated with
  HMAC-SHA256, stored as "salt@@@@iterations@@@@hmac@@@@iv@@@@ciphertext"
  (hex values)
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing import Any

    from cryptography.hazmat.primitives.serialization import KeySerializationEncryption

    from eztuf.types import PasswordProvider


# ///////////////////////////////////////////////////////////////
# IMPORTS
# ///////////////////////////////////////////////////////////////
# Standard library imports
import hashlib
import hmac
import json
import logging
import pathlib

# Third-party imports
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives.serialization import (
    BestAvailableEncryption,
    Encoding,
    NoEncryption,
    PrivateFormat,
)
from securesystemslib.signer import SSlibKey

# Local imports
from eztuf.repo._keys import _write_private_key, write_public_key

# ///////////////////////////////////////////////////////////////
# CONSTANTS
# ///////////////////////////////////////////////////////////////

logger = logging.getLogger(__name__)

ENCRYPTION_DELIMITER = "@@@@"
SUPPORTED_KEY_TYPE = "ed25519"


# ///////////////////////////////////////////////////////////////
# CLASSES
# ///////////////////////////////////////////////////////////////


class LegacyKeyError(ValueError):
    """A legacy key file cannot be converted."""


# ///////////////////////////////////////////////////////////////
# FUNCTIONS
# ///////////////////////////////////////////////////////////////


def legacy_keyid(key_dict: dict[str, Any]) -> str:
    """
    Compute the key ID of a legacy key as securesystemslib 0.x did.

    The ID is the SHA-256 digest of the canonical JSON form of the public key,
    including its "keyid_hash_algorithms" field. The current securesystemslib
    leaves that field out, so it would compute a different ID.
    """
    public_dict = {
        "keytype": key_dict["keytype"],
        "scheme": key_dict["scheme"],
        "keyid_hash_algorithms": key_dict["keyid_hash_algorithms"],
        "keyval": {"public": key_dict["keyval"]["public"]},
    }
    # for this ASCII-only dict, sorted compact JSON is the canonical form
    canonical = json.dumps(public_dict, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def convert_legacy_public_key(key_dict: dict[str, Any]) -> SSlibKey:
    """
    Convert a legacy public (or private) key dict to an SSlibKey.

    The key keeps its legacy ID. The "keyid_hash_algorithms" field is dropped,
    as in the root metadata that tufup wrote.
    """
    _check_key_dict(key_dict)
    keyid = legacy_keyid(key_dict)
    stored_keyid = key_dict.get("keyid")
    if stored_keyid is not None and stored_keyid != keyid:
        raise LegacyKeyError(f"stored key ID {stored_keyid} does not match {keyid}")
    return SSlibKey(
        keyid=keyid,
        keytype=key_dict["keytype"],
        scheme=key_dict["scheme"],
        keyval={"public": key_dict["keyval"]["public"]},
    )


def convert_legacy_private_key(
    key_dict: dict[str, Any], password: str | None = None
) -> bytes:
    """
    Convert a legacy private key dict to a PEM (PKCS#8) private key.

    The PEM is encrypted with the password, if one is given.
    """
    public_key = convert_legacy_public_key(key_dict)
    private_hex = key_dict["keyval"].get("private")
    if not isinstance(private_hex, str) or not private_hex:
        raise LegacyKeyError("missing private key value")
    try:
        private_key = Ed25519PrivateKey.from_private_bytes(_hex_to_bytes(private_hex))
    except ValueError as error:
        raise LegacyKeyError(f"invalid private key: {error}") from error
    derived_key = SSlibKey.from_crypto(private_key.public_key())
    if derived_key.keyval != public_key.keyval:
        raise LegacyKeyError("public key does not match private key")
    encryption: KeySerializationEncryption = NoEncryption()
    if password:
        encryption = BestAvailableEncryption(password.encode("utf-8"))
    return private_key.private_bytes(
        encoding=Encoding.PEM,
        format=PrivateFormat.PKCS8,
        encryption_algorithm=encryption,
    )


def decrypt_legacy_private_key(content: str, password: str) -> dict[str, Any]:
    """Decrypt a legacy encrypted private key file into a key dict."""
    parts = content.strip().split(ENCRYPTION_DELIMITER)
    if len(parts) != 5:
        raise LegacyKeyError("not a legacy encrypted key")
    salt_hex, iterations_str, hmac_hex, iv_hex, ciphertext_hex = parts
    try:
        iterations = int(iterations_str)
    except ValueError as error:
        raise LegacyKeyError("invalid iteration count") from error
    if not 1 <= iterations <= 10_000_000:
        raise LegacyKeyError("iteration count must be between 1 and 10000000")
    salt = _hex_to_bytes(salt_hex)
    iv = _hex_to_bytes(iv_hex)
    ciphertext = _hex_to_bytes(ciphertext_hex)
    symmetric_key = PBKDF2HMAC(
        algorithm=hashes.SHA256(), length=32, salt=salt, iterations=iterations
    ).derive(password.encode("utf-8"))
    expected_hmac = hmac.new(symmetric_key, ciphertext, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_hmac, hmac_hex):
        raise LegacyKeyError("decryption failed: wrong password or corrupt file")
    decryptor = Cipher(algorithms.AES(symmetric_key), modes.CTR(iv)).decryptor()
    plaintext = decryptor.update(ciphertext) + decryptor.finalize()
    try:
        return json.loads(plaintext.decode("utf-8"))
    except ValueError as error:
        raise LegacyKeyError("decrypted content is not a key") from error


def migrate_keys(
    source_dir: pathlib.Path | str,
    target_dir: pathlib.Path | str,
    *,
    password_provider: PasswordProvider | None = None,
) -> list[pathlib.Path]:
    """
    Convert all legacy key files in source_dir, recursively, to target_dir.

    Converted files get the same relative paths as the originals. Files that
    are not legacy keys are skipped. Original files are never modified, and
    existing files in target_dir are never overwritten. Encrypted private keys
    require a password_provider(path) callback, then are encrypted again with it.

    Returns the paths of the converted files.
    """
    source_dir = pathlib.Path(source_dir).resolve()
    target_dir = pathlib.Path(target_dir).resolve()
    if not source_dir.is_dir():
        raise NotADirectoryError(f"source directory not found: {source_dir}")
    if target_dir == source_dir or target_dir.is_relative_to(source_dir):
        raise ValueError("target directory must be outside the source directory")
    source_paths = sorted(path for path in source_dir.rglob("*") if path.is_file())
    target_paths = [target_dir / path.relative_to(source_dir) for path in source_paths]
    existing = [path for path in target_paths if path.exists()]
    if existing:
        raise FileExistsError(f"target files already exist: {existing}")
    converted = []
    for source_path, target_path in zip(source_paths, target_paths, strict=True):
        try:
            is_key = _convert_file(
                source_path, target_path, password_provider=password_provider
            )
        except LegacyKeyError as error:
            raise LegacyKeyError(f"cannot convert {source_path}: {error}") from error
        if is_key:
            logger.info("key file converted: %s -> %s", source_path, target_path)
            converted.append(target_path)
        else:
            logger.info("skipped, not a legacy key file: %s", source_path)
    return converted


# ------------------------------------------------
# PRIVATE HELPERS
# ------------------------------------------------


def _hex_to_bytes(value: str) -> bytes:
    try:
        return bytes.fromhex(value)
    except ValueError as error:
        raise LegacyKeyError(f"invalid hex value: {error}") from error


def _check_key_dict(key_dict: Any) -> None:
    if not isinstance(key_dict, dict) or not isinstance(key_dict.get("keyval"), dict):
        raise LegacyKeyError("not a legacy securesystemslib key")
    if key_dict.get("keytype") != SUPPORTED_KEY_TYPE:
        raise LegacyKeyError(f"unsupported key type: {key_dict.get('keytype')}")
    for field in ["scheme", "keyid_hash_algorithms"]:
        if field not in key_dict:
            raise LegacyKeyError(f"missing field: {field}")
    if not isinstance(key_dict["keyval"].get("public"), str):
        raise LegacyKeyError("missing public key value")


def _convert_file(
    source_path: pathlib.Path,
    target_path: pathlib.Path,
    *,
    password_provider: PasswordProvider | None = None,
) -> bool:
    """
    Convert one legacy key file. Returns False if the file is not a key.
    """
    try:
        content = source_path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return False
    password = None
    try:
        key_dict = json.loads(content)
    except ValueError:
        if content.count(ENCRYPTION_DELIMITER) != 4:
            return False
        if password_provider is None:
            raise LegacyKeyError(
                "A password provider is required for encrypted legacy keys"
            ) from None
        password = password_provider(source_path)
        if password is None:
            raise LegacyKeyError(
                "A password is required for encrypted legacy keys"
            ) from None
        key_dict = decrypt_legacy_private_key(content, password)
    if not isinstance(key_dict, dict) or "keyval" not in key_dict:
        return False
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if "private" in key_dict["keyval"]:
        # an encrypted key stays encrypted, with the same password
        _write_private_key(target_path, convert_legacy_private_key(key_dict, password))
    else:
        write_public_key(convert_legacy_public_key(key_dict), target_path)
    return True


# ///////////////////////////////////////////////////////////////
# PUBLIC API
# ///////////////////////////////////////////////////////////////

__all__ = [
    "LegacyKeyError",
    "convert_legacy_private_key",
    "convert_legacy_public_key",
    "decrypt_legacy_private_key",
    "legacy_keyid",
    "migrate_keys",
]
