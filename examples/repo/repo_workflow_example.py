# ///////////////////////////////////////////////////////////////
# EZTUF - Repository workflow example
# Project: eztuf
# ///////////////////////////////////////////////////////////////

"""
Create a complete example update repository, with keys and dummy app bundles.

The script illustrates the common repository operations: initialize the
repository, publish bundles and patches, sign with a threshold of root keys,
refresh an expiration date and rotate a root key. It is based on the
python-tuf basic repo example [1], and ported from tufup 0.9.0 (MIT License,
Copyright (c) 2022 Dennis).

Run it from a clone of eztuf:

    uv run python examples/repo/repo_workflow_example.py

It writes to examples/repo: the repository configuration file, the key store
(keystore/) and the repository content (repository/). Run it again for a new
repository: delete those first, or answer the prompts about existing keys.
Keys listed in ENCRYPTED_KEYS prompt for a password; leave it empty to store
the key unencrypted.

Serve the repository content for the client example:

    uv run python -m http.server -d examples/repo/repository

The same script regenerates the test data in tests/data. Set UPDATE_TEST_DATA
to "keys", "metadata", "targets" or "all" to choose what is rebuilt:

    UPDATE_TEST_DATA=all uv run python examples/repo/repo_workflow_example.py

In that mode no key is encrypted and the expiration dates lie far in the
future, so the test suite can sign and verify without prompts.

[1]: https://github.com/theupdateframework/python-tuf/blob/develop/examples/manual_repo/basic_repo.py
"""

# ///////////////////////////////////////////////////////////////
# IMPORTS
# ///////////////////////////////////////////////////////////////
# Standard library imports
import copy
import getpass
import logging
import os
import pathlib
import secrets
import shutil
import tempfile

# Local imports
from eztuf.repo import (
    DEFAULT_KEY_MAP,
    DEFAULT_KEYS_DIR_NAME,
    DEFAULT_META_DIR_NAME,
    DEFAULT_REPO_DIR_NAME,
    DEFAULT_TARGETS_DIR_NAME,
    Repository,
)

# ///////////////////////////////////////////////////////////////
# CONSTANTS
# ///////////////////////////////////////////////////////////////

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.DEBUG)

APP_NAME = "example_app"

# Default base directory
EXAMPLE_DIR = pathlib.Path(__file__).resolve().parent
BASE_DIR = EXAMPLE_DIR

# This script also creates or updates the test data, in which case some
# variables are overridden. Everything related to _UPDATE_TEST_DATA can be
# ignored for normal use.
_UPDATE_TEST_DATA = os.getenv("UPDATE_TEST_DATA")  # see dirs_to_clean for values
TEST_DATA_EXPIRATION_DAYS = None
if _UPDATE_TEST_DATA is not None:
    TEST_DATA_EXPIRATION_DAYS = 10000
    PROJECT_DIR = EXAMPLE_DIR.parent.parent
    BASE_DIR = PROJECT_DIR / "tests" / "data"
    logger.warning("updating test data in %s", BASE_DIR)

# Local example paths
KEYS_DIR = BASE_DIR / DEFAULT_KEYS_DIR_NAME
ONLINE_DIR = KEYS_DIR / "online_secrets"
OFFLINE_DIR_1 = KEYS_DIR / "offline_secrets_1"
OFFLINE_DIR_2 = KEYS_DIR / "offline_secrets_2"
REPO_DIR = BASE_DIR / DEFAULT_REPO_DIR_NAME
META_DIR = REPO_DIR / DEFAULT_META_DIR_NAME
TARGETS_DIR = REPO_DIR / DEFAULT_TARGETS_DIR_NAME

# Settings
EXPIRATION_DAYS = {
    "root": TEST_DATA_EXPIRATION_DAYS or 365,
    "targets": TEST_DATA_EXPIRATION_DAYS or 100,
    "snapshot": TEST_DATA_EXPIRATION_DAYS or 7,
    "timestamp": TEST_DATA_EXPIRATION_DAYS or 1,
}
THRESHOLDS = {"root": 2, "targets": 1, "snapshot": 1, "timestamp": 1}
KEY_MAP = copy.deepcopy(DEFAULT_KEY_MAP)
KEY_MAP["root"].append("root_two")  # use two keys for root
ENCRYPTED_KEYS = (
    [] if _UPDATE_TEST_DATA is not None else ["root", "root_two", "targets"]
)

# Custom metadata (for example, a list of changes)
DUMMY_METADATA = {"changes": ["this has changed", "that has changed", "..."]}

# Dummy app content sizes, in bytes
DUMMY_FILE_SIZE = int(1e5)
DUMMY_DELTA_SIZE = int(1e2)


# ///////////////////////////////////////////////////////////////
# FUNCTIONS
# ///////////////////////////////////////////////////////////////


def _key_password(path: pathlib.Path) -> str | None:
    if path.exists() and b"ENCRYPTED PRIVATE KEY" not in path.read_bytes():
        return None
    return getpass.getpass(f"Password for {path}: ")


def main() -> None:
    # The repository configuration file is read from and written to the
    # current working directory: keep it next to this example.
    os.chdir(EXAMPLE_DIR)

    if _UPDATE_TEST_DATA is not None:
        _clean_test_data(_UPDATE_TEST_DATA)

    # Create repository instance
    repo = Repository(
        app_name=APP_NAME,
        repo_dir=REPO_DIR,
        keys_dir=KEYS_DIR,
        key_map=KEY_MAP,
        expiration_days=EXPIRATION_DAYS,
        encrypted_keys=ENCRYPTED_KEYS,
        thresholds=THRESHOLDS,
    )

    # Save configuration (JSON file)
    repo.save_config()

    # Initialize repository (creates keys and root metadata, if necessary)
    repo.initialize(password_provider=_key_password)

    # The keys are initially created in the same dir, but the private keys must
    # remain secret, so we typically want to move them to different locations.
    # Disclaimer: This is just an example, *NOT* a guideline.
    for private_key_name, dst_dir in [
        ("root", OFFLINE_DIR_1),
        ("root_two", OFFLINE_DIR_2),
        ("targets", OFFLINE_DIR_1),
        ("snapshot", ONLINE_DIR),
        ("timestamp", ONLINE_DIR),
    ]:
        private_key_path = KEYS_DIR / private_key_name
        if private_key_path.exists():
            dst_dir.mkdir(exist_ok=True)
            private_key_path.rename(dst_dir / private_key_name)

    # Create dummy application bundle (e.g. a PyInstaller bundle)
    TARGETS_DIR.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as temp_dir:
        dummy_bundle_dir = pathlib.Path(temp_dir)
        # include the root metadata file with the bundle (e.g. when using
        # PyInstaller this could be automated using the .spec file)
        shutil.copy(src=repo.roles.file_path(role_name="root"), dst=dummy_bundle_dir)
        # create initial dummy app file
        dummy_file_content = secrets.token_bytes(DUMMY_FILE_SIZE)
        dummy_file_path = dummy_bundle_dir / "dummy.exe"
        dummy_file_path.write_bytes(dummy_file_content)

        # Create archive from app bundle and register metadata
        repo.add_bundle(new_version="1.0", new_bundle_dir=dummy_bundle_dir)
        repo.publish_changes(
            password_provider=_key_password,
            private_key_dirs=[OFFLINE_DIR_1, ONLINE_DIR],
        )

        # threshold signing (assuming we are on the other key owner's system)
        repo.threshold_sign(role_name="root", private_key_dirs=[OFFLINE_DIR_2])

        # register additional target files (as updates become available over time)
        new_versions = ["2.0", "3.0rc0", "4.0a0"]
        for new_version in new_versions:
            # Time goes by: initialize repo from config
            repo = Repository.from_config()

            # Create dummy content for new update
            if new_version == new_versions[-1]:
                # large change (total patch size larger than full archive size)
                dummy_file_content = secrets.token_bytes(DUMMY_FILE_SIZE)
            else:
                # small change
                dummy_file_content += secrets.token_bytes(DUMMY_DELTA_SIZE)
            dummy_file_path.write_bytes(dummy_file_content)

            # Create archive and patch and register the new update (here we
            # sign everything at once, for convenience)
            repo.add_bundle(
                new_version=new_version,
                new_bundle_dir=dummy_bundle_dir,
                # example of optional custom metadata
                custom_metadata=DUMMY_METADATA.copy(),
                # "required" updates are exceptional and should be avoided if
                # possible, but we include one here just for completeness
                required=new_version == "2.0",
            )
            repo.publish_changes(
                password_provider=_key_password,
                private_key_dirs=[OFFLINE_DIR_1, OFFLINE_DIR_2, ONLINE_DIR],
            )

    # Time goes by: initialize repo from config
    repo = Repository.from_config()

    # Re-sign expired roles (downstream roles are refreshed automatically)
    repo.refresh_expiration_date(role_name="snapshot", days=9)
    repo.publish_changes(
        password_provider=_key_password,
        private_key_dirs=[ONLINE_DIR],
    )

    # Time goes by: rotate root key (new key is not encrypted, for convenience
    # only)
    new_private_key_path = OFFLINE_DIR_2 / "root_three"
    repo = Repository.from_config()
    new_public_key_path = repo.keys.create_key_pair(
        private_key_path=new_private_key_path, encrypted=False
    )
    repo.replace_key(
        old_key_name="root_two",
        new_public_key_path=new_public_key_path,
        new_private_key_encrypted=False,
    )
    repo.publish_changes(
        password_provider=_key_password,
        private_key_dirs=[OFFLINE_DIR_1, OFFLINE_DIR_2, ONLINE_DIR],
    )

    # restore example config if necessary (ignore for normal use)
    if _UPDATE_TEST_DATA is not None:
        repo.keys_dir = EXAMPLE_DIR / DEFAULT_KEYS_DIR_NAME
        repo.repo_dir = EXAMPLE_DIR / DEFAULT_REPO_DIR_NAME
        repo.save_config()


# ------------------------------------------------
# PRIVATE HELPERS
# ------------------------------------------------


def _clean_test_data(scope: str) -> None:
    """Remove the test data files that the given scope rebuilds."""
    dirs_to_clean = {
        "keys": [KEYS_DIR, META_DIR],  # metadata depends on keys
        "metadata": [META_DIR],
        "targets": [TARGETS_DIR, META_DIR],  # metadata depends on targets
        "all": [KEYS_DIR, META_DIR, TARGETS_DIR],
    }
    dirs = dirs_to_clean.get(scope, [])
    if KEYS_DIR in dirs:
        # the private keys sit in subdirectories of the key store
        for key_dir in [ONLINE_DIR, OFFLINE_DIR_1, OFFLINE_DIR_2]:
            shutil.rmtree(key_dir, ignore_errors=True)
    for dir_path in dirs:
        _remove_generated_files(dir_path)


def _remove_generated_files(dir_path: pathlib.Path) -> None:
    """Remove the metadata, target and public key files of a directory."""
    if not dir_path.exists():
        return
    for path in dir_path.iterdir():
        if path.suffix in [".gz", ".patch", ".json", ".pub"]:
            path.unlink()


# ///////////////////////////////////////////////////////////////
# MAIN ENTRY POINT
# ///////////////////////////////////////////////////////////////

if __name__ == "__main__":
    main()
