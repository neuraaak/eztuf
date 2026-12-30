# ///////////////////////////////////////////////////////////////
# EZTUF - Tests for the update client
# Project: eztuf
# ///////////////////////////////////////////////////////////////

# ///////////////////////////////////////////////////////////////
# IMPORTS
# ///////////////////////////////////////////////////////////////
# Standard library imports
import filecmp
import gzip
import io
import json
import logging
import os
import pathlib
import shutil
import tarfile
import unittest
import zipfile
from unittest.mock import Mock, patch

# Third-party imports
import packaging.version
import tuf.api.exceptions
import urllib3
from tuf.api.metadata import Targets
from tuf.ngclient import TargetFile

# Local imports
import eztuf.client
from eztuf.client import SUFFIX_FAILED, AuthUrllib3Fetcher, Client
from eztuf.common import TargetMeta
from tests import TEST_REPO_DIR, TempDirTestCase

# ///////////////////////////////////////////////////////////////
# CONSTANTS
# ///////////////////////////////////////////////////////////////

ROOT_FILENAME = "root.json"
TARGETS_FILENAME = "targets.json"
SNAPSHOT_FILENAME = "snapshot.json"
TIMESTAMP_FILENAME = "timestamp.json"


# ///////////////////////////////////////////////////////////////
# TESTS
# ///////////////////////////////////////////////////////////////


class ClientTests(TempDirTestCase):
    def setUp(self) -> None:
        super().setUp()
        # directory where the parent application is installed (e.g.
        # %PROGRAMFILES%\MyApp or %LOCALAPPDATA%\Programs\MyApp on Windows 10)
        # https://docs.microsoft.com/en-us/windows/win32/msi/installation-context
        self.app_install_dir = self.temp_dir_path / "programs" / "example"
        self.app_install_dir.mkdir(parents=True)
        # directories must be created by parent application
        self.metadata_dir = self.temp_dir_path / "metadata"
        self.target_dir = self.temp_dir_path / "targets"
        self.metadata_dir.mkdir()
        self.target_dir.mkdir()
        # parent application must be shipped with root metadata, and must
        # ensure it is placed in the metadata_dir (without version in filename)
        shutil.copy(
            src=TEST_REPO_DIR / "metadata" / ("1." + ROOT_FILENAME),
            dst=self.metadata_dir / ROOT_FILENAME,
        )
        # kwargs for client initializer
        self.client_kwargs = {
            "app_name": "example_app",
            "app_install_dir": self.app_install_dir,
            "current_version": "1.0",
            "metadata_dir": self.metadata_dir,
            "metadata_base_url": "http://localhost:8000/metadata/",
            "target_dir": self.target_dir,
            "target_base_url": "http://localhost:8000/targets/",
            "session_auth": {"http://localhost:8000": ("username", "password")},
        }

    def mock_download_metadata(
        self, rolename: str, length: int, version: int | None = None
    ) -> bytes:
        if rolename == "root":
            # indicate current root is newest version
            raise tuf.api.exceptions.DownloadHTTPError(status_code=404, message="")
        # read from the test repo dir, instead of actually downloading
        filename = f"{rolename}.json"
        if version:
            filename = f"{version}.{filename}"
        file_path = TEST_REPO_DIR / "metadata" / filename
        return file_path.read_bytes()

    def get_refreshed_client(self):
        # refresh to load targets metadata (mock to prevent actual download)
        client = Client(**self.client_kwargs)
        with patch.object(client, "_download_metadata", self.mock_download_metadata):
            client.refresh()
        # ensure current archive exists (dummy)
        shutil.copy(
            src=TEST_REPO_DIR / "targets" / client.current_archive.path.name,
            dst=client.current_archive_local_path,
        )
        return client

    def test_init_no_metadata(self):
        # cannot initialize without root metadata file
        (self.metadata_dir / ROOT_FILENAME).unlink()
        with self.assertRaises(FileNotFoundError):
            Client(**self.client_kwargs)

    def test_init(self):
        client = Client(**self.client_kwargs)
        # Client is a subclass of tuf.ngclient.Updater, so it automatically
        # loads and verifies the local root metadata file
        self.assertTrue(client._trusted_set.root)
        self.assertIsInstance(client._fetcher, AuthUrllib3Fetcher)
        # other metadata is not available yet
        for role_name in ["targets", "snapshot", "timestamp"]:
            # see python-tuf #2250
            self.assertNotIn(role_name, client._trusted_set)

    def test_init_bootstrap(self):
        # the root shipped with the application is passed as bytes, so no
        # root.json is needed in metadata_dir
        (self.metadata_dir / ROOT_FILENAME).unlink()
        bootstrap = (TEST_REPO_DIR / "metadata" / ("1." + ROOT_FILENAME)).read_bytes()
        client = Client(**self.client_kwargs, bootstrap=bootstrap)
        self.assertEqual(1, client._trusted_set.root.version)
        # python-tuf caches the bootstrap root and links root.json to it
        self.assertTrue((self.metadata_dir / "root_history" / "1.root.json").exists())
        self.assertTrue((self.metadata_dir / ROOT_FILENAME).exists())

    def test_init_bootstrap_invalid(self):
        with self.assertRaises(tuf.api.exceptions.RepositoryError):
            Client(**self.client_kwargs, bootstrap=b"{}")

    def test_init_bootstrap_overrides_local_root(self):
        # an explicit bootstrap root wins over a root.json found in metadata_dir
        (self.metadata_dir / ROOT_FILENAME).write_bytes(b"not a root")
        bootstrap = (TEST_REPO_DIR / "metadata" / ("1." + ROOT_FILENAME)).read_bytes()
        client = Client(**self.client_kwargs, bootstrap=bootstrap)
        self.assertEqual(1, client._trusted_set.root.version)

    def test_refresh_bootstrap_root_rotation(self):
        # starting from the bootstrap root (version 1), refresh must fetch and
        # verify the newer root (version 2) published by the repository
        (self.metadata_dir / ROOT_FILENAME).unlink()
        bootstrap = (TEST_REPO_DIR / "metadata" / ("1." + ROOT_FILENAME)).read_bytes()
        client = Client(**self.client_kwargs, bootstrap=bootstrap)

        def mock_download_metadata(rolename, length, version=None):
            if rolename == "root":
                file_path = TEST_REPO_DIR / "metadata" / f"{version}.root.json"
                if not file_path.exists():
                    raise tuf.api.exceptions.DownloadHTTPError(
                        status_code=404, message=""
                    )
                return file_path.read_bytes()
            return self.mock_download_metadata(rolename, length, version)

        with patch.object(client, "_download_metadata", mock_download_metadata):
            client.refresh()
        self.assertEqual(2, client._trusted_set.root.version)
        self.assertTrue((self.metadata_dir / "root_history" / "2.root.json").exists())
        self.assertTrue(client.trusted_target_metas)

    def test_trusted_targets_internal_api(self):
        # Client._trusted_targets relies on the private Updater._trusted_set;
        # this fails loudly if python-tuf changes it
        client = Client(**self.client_kwargs)
        self.assertIsNone(client._trusted_targets())
        with patch.object(client, "_download_metadata", self.mock_download_metadata):
            client.refresh()
        self.assertIsInstance(client._trusted_targets(), Targets)

    def test_trusted_target_metas_before_refresh(self):
        client = Client(**self.client_kwargs)
        with self.assertLogs(logger="eztuf.client", level=logging.WARNING):
            self.assertEqual([], client.trusted_target_metas)

    def test_trusted_target_metas(self):
        client = self.get_refreshed_client()
        self.assertTrue(client.trusted_target_metas)
        # The archives have custom metadata from the user, as defined in the
        # repo_workflow_example.py script. The patches have custom metadata for .tar
        # integrity check (internal).
        for meta in client.trusted_target_metas:
            with self.subTest(msg=meta):
                if str(meta.version) != "1.0":
                    if meta.is_archive:
                        self.assertTrue(meta.custom)
                        example_key = "changes"  # see repo workflow example
                        self.assertIn(example_key, meta.custom)
                    else:
                        # patches must have tar hash information
                        self.assertIn("tar_hash", meta.custom_internal)

    def test_get_targetinfo(self):
        client = self.get_refreshed_client()
        target_path_str = "example_app-1.0.tar.gz"
        target_meta = TargetMeta(target_path=target_path_str)
        for target_path in [target_path_str, target_meta]:
            target_info = client.get_targetinfo(target_path=target_path)
            with self.subTest(msg=target_path):
                self.assertIsInstance(target_info, TargetFile)

    def test_updates_available(self):
        client = Client(**self.client_kwargs)
        # test check_for_updates not called
        with self.assertLogs(logger="eztuf.client", level=logging.WARNING) as cm:
            self.assertFalse(client.updates_available)
        self.assertIn("check_for_updates", cm.output[0])
        # test check_for_updates called and update available
        client.new_targets = {"dummy": None}
        self.assertTrue(client.updates_available)

    def test_download_and_apply_update(self):
        # just for completeness...
        mock_download = Mock(return_value=True)
        mock_apply = Mock(return_value=True)
        mock_install = Mock()
        with patch.multiple(
            Client, _download_updates=mock_download, _apply_updates=mock_apply
        ):
            client = self.get_refreshed_client()
            client.new_targets = {"dummy": None}
            client.download_and_apply_update(install=mock_install)
        self.assertTrue(mock_download.called)
        self.assertTrue(mock_apply.called)
        self.assertIn(mock_install, mock_apply.call_args.kwargs.values())

    def test_required_refresh_raises_repository_error(self):
        import eztuf

        client = Client(**self.client_kwargs, refresh_required=True)
        for error in (
            tuf.api.exceptions.DownloadError("offline"),
            tuf.api.exceptions.UnsignedMetadataError("unsigned"),
        ):
            with (
                self.subTest(error=error),
                patch.object(client, "refresh", side_effect=error),
                self.assertRaises(eztuf.RepositoryError) as raised,
            ):
                client.check_for_updates()
            self.assertIs(error, raised.exception.__cause__)
            self.assertIsInstance(raised.exception, eztuf.EztufError)

    def test_public_update_reports_outcomes(self):
        import eztuf

        client = Client(**self.client_kwargs)
        client.new_targets = {}
        self.assertFalse(client.download_and_apply_update())
        client.new_targets = {Mock(): Mock()}
        failure = OSError("disk full")
        with (
            patch.object(client, "_download_updates", side_effect=failure),
            self.assertRaises(eztuf.UpdateError) as raised,
        ):
            client.download_and_apply_update()
        self.assertIs(failure, raised.exception.__cause__)
        with (
            patch.object(client, "_download_updates", return_value=False),
            self.assertRaises(eztuf.UpdateError),
        ):
            client.download_and_apply_update()
        for outcome in (False, True):
            with (
                patch.object(client, "_download_updates", return_value=True),
                patch.object(client, "_apply_updates", return_value=outcome),
            ):
                self.assertIs(outcome, client.download_and_apply_update())

    def test_gui_receives_verified_extraction_and_version_metadata(self):
        client = self.get_refreshed_client()
        with patch.object(client, "refresh"):
            client.check_for_updates(patch=False)
        archive = TEST_REPO_DIR / "targets" / client.new_archive_local_path.name
        shutil.copy2(archive, client.new_archive_local_path)
        with (
            patch("eztuf.client.install_gui_update") as gui,
            patch(
                "builtins.input", side_effect=AssertionError("terminal confirmation")
            ),
        ):
            client.download_and_apply_update(
                gui=True,
                gui_theme="dark",
                gui_accent="#009978",
                gui_fallback=False,
                gui_language="fr",
                gui_buttons="pill",
                gui_icon="icon.png",
                gui_background="ripple",
                gui_layout="split",
                restart_command=[
                    "/app/example",
                    "--do-something",
                    "--but-not-like-that",
                ],
            )
        call = gui.call_args.kwargs
        self.assertTrue(any(call["src_dir"].iterdir()))
        self.assertEqual(call["dst_dir"], self.app_install_dir)
        self.assertEqual("1.0", call["current_version"])
        self.assertEqual("2.0", call["new_version"])
        self.assertEqual("dark", call["theme"])
        self.assertEqual("#009978", call["accent"])
        self.assertEqual("fr", call["language"])
        self.assertEqual("pill", call["buttons"])
        self.assertEqual("icon.png", call["icon"])
        self.assertEqual("ripple", call["background"])
        self.assertEqual("split", call["layout"])
        self.assertFalse(call["auto_start"])
        self.assertIsNone(call["fallback"])
        self.assertEqual(
            ["/app/example", "--do-something", "--but-not-like-that"],
            call["restart_command"],
        )

    def test_gui_cancellation_and_acceptance_reach_the_public_api(self):
        from eztuf import updater

        binary = self.temp_dir_path / "eztuf-updater-gui"
        binary.write_bytes(b"bundled GUI fixture")
        for accepted in (False, True):
            with self.subTest(accepted=accepted):
                client = self.get_refreshed_client()
                with patch.object(client, "refresh"):
                    client.check_for_updates(patch=False)
                archive = TEST_REPO_DIR / "targets" / client.new_archive_local_path.name
                shutil.copy2(archive, client.new_archive_local_path)
                unchanged = self.app_install_dir / "keep.txt"
                unchanged.write_bytes(b"installed application")
                process = Mock(returncode=None if accepted else 0)
                process.poll.return_value = None if accepted else 0

                def start_process(*_args, accepted=accepted, process=process, **kwargs):
                    state = pathlib.Path(kwargs["cwd"]) / "state.json"
                    state.write_text(
                        json.dumps(
                            {
                                "protocol": 1,
                                "state": "accepted" if accepted else "ready",
                            }
                        )
                    )
                    return process

                with (
                    patch.object(updater, "_active_gui", None),
                    patch.object(updater, "get_updater_path", return_value=binary),
                    patch.object(
                        updater.subprocess, "Popen", side_effect=start_process
                    ),
                    patch.object(updater.atexit, "register") as register,
                    patch("eztuf.client.install_update") as fallback,
                ):
                    if accepted:
                        with self.assertRaises(SystemExit) as exited:
                            client.download_and_apply_update(gui=True)
                        self.assertEqual(0, exited.exception.code)
                        register.assert_called_once_with(updater._release_gate, process)
                        process.stdin.close.assert_not_called()
                        self.assertIs(process, updater._active_gui)
                    else:
                        self.assertIs(False, client.download_and_apply_update(gui=True))
                        process.stdin.close.assert_called_once()
                        register.assert_not_called()
                        self.assertIsNone(updater._active_gui)
                    fallback.assert_not_called()
                self.assertEqual(b"installed application", unchanged.read_bytes())
                self.assertTrue(client.new_archive_local_path.is_file())
                self.assertTrue(any(client.extract_dir.iterdir()))

    def test_custom_installer_can_cancel_and_keep_legacy_none_result(self):
        for outcome in (None, True, False):
            with self.subTest(outcome=outcome):
                client = self.get_refreshed_client()
                with patch.object(client, "refresh"):
                    client.check_for_updates(patch=False)
                archive = TEST_REPO_DIR / "targets" / client.new_archive_local_path.name
                shutil.copy2(archive, client.new_archive_local_path)
                install = Mock(return_value=outcome)
                self.assertIs(
                    outcome is not False,
                    client.download_and_apply_update(
                        skip_confirmation=True, install=install
                    ),
                )
                install.assert_called_once()

    def test_check_for_updates(self):
        client = self.get_refreshed_client()
        with patch.object(client, "refresh", Mock()):
            # expectations (based on targets in tests/data/repository, but ignoring
            # required releases):
            # - pre=None, '', or 'invalid':
            #     only full releases are included, so this finds 2.0 (patch)
            # - pre='a': finds all, but total patch size exceeds archive size
            # - pre='b': there is no 'b' release, so this finds same as 'rc'
            # - pre='rc': finds 2.0 and 3.0rc0, total patch size smaller than archive
            for pre, expected in [
                (None, 1),
                ("", 1),
                ("a", 1),
                ("b", 2),
                ("rc", 2),
                ("invalid", 1),
            ]:
                with self.subTest(msg=pre):
                    # verify that we always find the required release, unless we
                    # explicitly set ignore_required=True
                    required_version = "2.0"
                    target_meta = client.check_for_updates(pre=pre)
                    self.assertEqual(required_version, str(target_meta.version))
                    # for the actual test we want to treat all versions as not-required
                    target_meta = client.check_for_updates(
                        pre=pre, ignore_required=True
                    )
                    self.assertTrue(expected and target_meta)
                    self.assertEqual(expected, len(client.new_targets))
                    self.assertTrue(
                        all(
                            getattr(item, "is_archive" if pre == "a" else "is_patch")
                            for item in client.new_targets
                        )
                    )
                    # verify that we can access custom metadata where needed
                    if target_meta.is_patch:
                        self.assertTrue(target_meta.custom)

    def test_check_for_updates_already_up_to_date(self):
        self.client_kwargs["current_version"] = "4.0a0"
        client = self.get_refreshed_client()
        with patch.object(client, "refresh", Mock()):
            self.assertFalse(client.check_for_updates(pre="a"))

    def test_check_for_updates_current_archive_missing(self):
        client = self.get_refreshed_client()
        # remove current archive dummy
        client.current_archive_local_path.unlink()
        with patch.object(client, "refresh", Mock()):
            for pre in [None, "a", "b", "rc"]:
                self.assertTrue(client.check_for_updates(pre=pre))
                target_meta = next(iter(client.new_targets.keys()))
                self.assertTrue(target_meta.is_archive)

    def test_check_for_updates_failed_patch(self):
        client = self.get_refreshed_client()
        # first verify that we would normally get a patch update
        with patch.object(client, "refresh", Mock()):
            client.check_for_updates()
            target_meta = next(iter(client.new_targets.keys()))
            self.assertTrue(target_meta.is_patch)
        # copy the patch into the client cache to simulate existing failed patch
        client_cache_dir = pathlib.Path(client.target_dir)
        shutil.copy(
            src=TEST_REPO_DIR / "targets" / target_meta.filename,
            dst=client_cache_dir / (target_meta.filename + SUFFIX_FAILED),
        )
        # test: should fall back on full archive update
        with patch.object(client, "refresh", Mock()):
            with self.assertLogs(level="DEBUG") as logs:
                client.check_for_updates()
                target_meta = next(iter(client.new_targets.keys()))
            self.assertTrue(target_meta.is_archive)
            self.assertIn("aborting", "".join(logs.output))

    def test_check_for_updates_after_patch(self):
        """
        Our patching process ensures that the reconstructed uncompressed .tar archive
        is identical to the uncompressed original. However, the gzip compressed
        archives are likely to be different (gzip output is not guaranteed to be
        identical, between implementations, even for identical input). This means the
        hash of a *reconstructed* .tar.gz file most likely does not match the hash of
        the original .tar.gz file (as found in the tuf metadata). This test verifies
        that the tuf target hash mismatch does not impede the patch update process.
        """
        client = self.get_refreshed_client()
        # copy current compressed archive for reference
        original_gz = client.current_archive_local_path.with_name("original.tar.gz")
        shutil.copy(src=client.current_archive_local_path, dst=original_gz)
        # decompress and recompress archive, as if it were reconstructed from patch
        with (
            gzip.open(original_gz, "rb") as src,
            gzip.open(client.current_archive_local_path, "wb") as dst,
        ):
            dst.write(src.read())
        # verify that the two .tar.gz files are indeed different (even though the
        # uncompressed .tar content is identical)
        self.assertFalse(
            filecmp.cmp(original_gz, client.current_archive_local_path, shallow=False)
        )
        # test: even though the .tar.gz hash does not match the one in the tuf
        # metadata, a patch update should be scheduled
        with patch.object(client, "refresh", Mock()):
            archive_meta = client.check_for_updates()
            # check_for_updates always returns *archive* meta (or None), even if the
            # actual update is a *patch*
            self.assertTrue(archive_meta)
            # verify that the update is a *patch*
            target_meta = next(iter(client.new_targets.keys()))
            self.assertTrue(target_meta.is_patch)

    def test__download_updates(self):
        client = Client(**self.client_kwargs)
        client.new_targets = {Mock(): Mock()}
        for cached_path, downloaded_path in [("cached", None), (None, "downloaded")]:
            with patch.multiple(
                client,
                find_cached_target=Mock(return_value=cached_path),
                download_target=Mock(return_value=downloaded_path),
            ):
                self.assertTrue(client._download_updates(progress_hook=None))
                local_path = next(iter(client.downloaded_target_files.values()))
                if cached_path:
                    self.assertEqual(cached_path, str(local_path))
                else:
                    self.assertEqual(downloaded_path, str(local_path))

    def _cache_archive(self, version):
        filename = f"example_app-{version}.tar.gz"
        destination = self.target_dir / filename
        shutil.copy2(TEST_REPO_DIR / "targets" / filename, destination)
        return destination

    def _check_without_network(self, client):
        with patch.object(client, "_download_metadata", self.mock_download_metadata):
            return client.check_for_updates(patch=False)

    def test_cleanup_waits_until_new_version_is_reported(self):
        old = self._cache_archive("1.0")
        current = self._cache_archive("2.0")
        future = self._cache_archive("3.0rc0")
        client = Client(**self.client_kwargs)
        self._check_without_network(client)
        self.assertTrue(
            client.download_and_apply_update(skip_confirmation=True, install=Mock())
        )
        # Returning from an asynchronous installer does not prove installation.
        self.assertTrue(old.exists())
        self.assertTrue(current.exists())
        staging = client.extract_dir
        self.assertTrue(staging.is_dir())
        kwargs = {**self.client_kwargs, "current_version": "2.0"}
        restarted = Client(**kwargs)
        self._check_without_network(restarted)
        self.assertFalse(old.exists())
        self.assertTrue(current.exists())
        self.assertTrue(future.exists())
        self.assertTrue(staging.is_dir())
        restarted = Client(**kwargs)
        self._check_without_network(restarted)
        self.assertTrue(current.exists())

    def test_cancellation_and_failed_preparation_keep_retry_inputs(self):
        base = self._cache_archive("1.0")
        update = self._cache_archive("2.0")
        client = Client(**self.client_kwargs)
        self._check_without_network(client)
        self.assertFalse(
            client.download_and_apply_update(
                install=Mock(), confirm=lambda _prompt: False
            )
        )
        self.assertTrue(base.exists())
        self.assertTrue(update.exists())
        with (
            patch.object(
                client, "_prepare_new_archive", side_effect=ValueError("invalid update")
            ),
            self.assertRaises(eztuf.client.UpdateError),
        ):
            client.download_and_apply_update(skip_confirmation=True, install=Mock())
        failed = update.with_suffix(update.suffix + SUFFIX_FAILED)
        self.assertTrue(failed.exists())
        client = Client(**self.client_kwargs)
        self._check_without_network(client)
        self.assertTrue(base.exists())
        self.assertTrue(failed.exists())
        self._cache_archive("2.0")
        self.assertTrue(
            client.download_and_apply_update(skip_confirmation=True, install=Mock())
        )
        self.assertTrue(base.exists())
        self.assertTrue(failed.exists())

    def test_cleanup_preserves_unknown_corrupt_and_extraction_files(self):
        old = self._cache_archive("1.0")
        old.write_bytes(b"not the signed archive")
        self._cache_archive("2.0")
        preserved = [
            self.target_dir / "notes.txt",
            self.target_dir / "other_app-0.1.tar.gz",
            self.target_dir / "example_app-0.1.tar.gz",
            self.target_dir / "example_app-1.0.tar.gz.failed",
            self.target_dir / "example_app-2.0.patch",
            self.target_dir / "staging/app.txt",
        ]
        for path in preserved:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"keep")
        client = Client(**{**self.client_kwargs, "current_version": "2.0"})
        self._check_without_network(client)
        self.assertEqual(b"not the signed archive", old.read_bytes())
        self.assertTrue(all(path.exists() for path in preserved))

    def test_failed_refresh_does_not_clean_old_archives(self):
        old = self._cache_archive("1.0")
        client = Client(**{**self.client_kwargs, "current_version": "2.0"})
        with patch.object(client, "_download_metadata", self.mock_download_metadata):
            client.refresh()
        with patch.object(
            client, "refresh", side_effect=tuf.api.exceptions.DownloadError("offline")
        ):
            self.assertIsNone(client.check_for_updates())
        self.assertTrue(old.exists())

    @unittest.skipIf(os.name == "nt", "symlink creation may require Windows privileges")
    def test_cleanup_skips_symlinks_to_other_files(self):
        outside = self.temp_dir_path / "outside.tar.gz"
        shutil.copy2(TEST_REPO_DIR / "targets/example_app-1.0.tar.gz", outside)
        cached = self.target_dir / "example_app-1.0.tar.gz"
        cached.symlink_to(outside)
        client = Client(**{**self.client_kwargs, "current_version": "2.0"})
        self._check_without_network(client)
        self.assertTrue(cached.is_symlink())
        self.assertTrue(outside.exists())

    def test_cleanup_preserves_a_file_replaced_during_verification(self):
        cached = self._cache_archive("1.0")
        replacement = self.target_dir / "replacement"
        replacement.write_bytes(b"new unrelated content")
        client = Client(**{**self.client_kwargs, "current_version": "2.0"})
        verify = client.find_cached_target

        def replace_after_verification(targetinfo, filepath=None):
            result = verify(targetinfo, filepath)
            if filepath == str(cached):
                replacement.replace(cached)
            return result

        with patch.object(
            client, "find_cached_target", side_effect=replace_after_verification
        ):
            self._check_without_network(client)
        self.assertEqual(b"new unrelated content", cached.read_bytes())

    def test_cleanup_permission_failure_does_not_block_update_check(self):
        self._cache_archive("1.0")
        client = Client(**{**self.client_kwargs, "current_version": "2.0"})
        with patch.object(pathlib.Path, "unlink", side_effect=PermissionError("busy")):
            self._check_without_network(client)
        self.assertTrue((self.target_dir / "example_app-1.0.tar.gz").exists())

    def test_prepare_archive_validation_failures(self):
        client = Client(**self.client_kwargs)
        with self.assertRaisesRegex(ValueError, "no new archive selected"):
            client._prepare_new_archive()
        archive = self.temp_dir_path / "missing.tar.gz"
        client.new_archive_local_path = archive
        first = TargetMeta(name="example_app", version="2.0")
        second = TargetMeta(name="example_app", version="3.0")
        client.downloaded_target_files = {first: archive, second: archive}
        with self.assertRaisesRegex(ValueError, "only one downloaded"):
            client._prepare_new_archive()
        client.downloaded_target_files = {first: archive}
        with self.assertRaisesRegex(FileNotFoundError, "does not exist"):
            client._prepare_new_archive()
        patch_meta = TargetMeta(name="example_app", version="2.0", is_archive=False)
        client.downloaded_target_files = {patch_meta: archive, first: archive}
        with self.assertRaisesRegex(ValueError, "must be patches"):
            client._prepare_new_archive()

    def test__apply_updates(self):
        client = self.get_refreshed_client()
        # copy files from test data to temporary client cache
        client.downloaded_target_files = {}
        for target_meta in client.trusted_target_metas:
            if target_meta.is_patch and str(target_meta.version) in ["2.0", "3.0rc0"]:
                src_path = TEST_REPO_DIR / "targets" / target_meta.filename
                dst_path = pathlib.Path(client.target_dir, target_meta.filename)
                shutil.copy(src=src_path, dst=dst_path)
                client.downloaded_target_files[target_meta] = dst_path
        # specify new archive (normally done in _check_updates)
        archives = [
            tp
            for tp in client.trusted_target_metas
            if tp.is_archive and str(tp.version) == "3.0rc0"
        ]
        client.new_archive_info = client.get_targetinfo(archives[-1])
        client.new_archive_local_path = pathlib.Path(
            client.target_dir, client.new_archive_info.path
        )
        # tests
        with self.subTest(msg="with confirmation"):
            mock_install = Mock()
            with patch("builtins.input", Mock(return_value="y")):
                client._apply_updates(
                    install=mock_install,
                    skip_confirmation=False,
                    confirm=lambda _prompt: True,
                )
            self.assertTrue(any(client.extract_dir.iterdir()))
            self.assertTrue(mock_install.called)
        with self.subTest(msg="skip confirmation"):
            mock_install = Mock()
            client._apply_updates(install=mock_install, skip_confirmation=True)
            mock_install.assert_called()
        with self.subTest(msg="patch failure due to mismatch"):
            mock_install = Mock()
            with (
                patch.object(
                    eztuf.client.Patcher,
                    "_verify_tar_size_and_hash",
                    Mock(side_effect=Exception()),
                ),
                self.assertRaises(eztuf.client.UpdateError),
            ):
                client._apply_updates(install=mock_install, skip_confirmation=True)
            mock_install.assert_not_called()
            target_paths = pathlib.Path(client.target_dir).iterdir()
            self.assertTrue(any(path.suffix == SUFFIX_FAILED for path in target_paths))

    def test_unsafe_archives_are_rejected(self):
        for kind in ("traversal", "symlink", "zip", "zip_windows"):
            with self.subTest(kind=kind):
                archive = self.temp_dir_path / (
                    "bad.zip" if kind.startswith("zip") else "bad.tar.gz"
                )
                if kind.startswith("zip"):
                    with zipfile.ZipFile(archive, "w") as bundle:
                        bundle.writestr(
                            "../outside" if kind == "zip" else "C:/outside", "bad"
                        )
                    error = ValueError
                else:
                    with tarfile.open(archive, "w:gz") as bundle:
                        member = tarfile.TarInfo(
                            "../outside" if kind == "traversal" else "link"
                        )
                        if kind == "symlink":
                            member.type = tarfile.SYMTYPE
                            member.linkname = str(self.temp_dir_path / "outside")
                        bundle.addfile(member)
                    error = tarfile.FilterError
                client = Client(**self.client_kwargs)
                install = Mock()
                with (
                    patch.object(client, "_prepare_new_archive", return_value=archive),
                    self.assertRaises(error),
                ):
                    client._apply_updates(install=install, skip_confirmation=True)
                install.assert_not_called()
                self.assertFalse((self.temp_dir_path / "outside").exists())

    def test_extraction_isolated_between_attempts_and_clients(self):
        archive = self.temp_dir_path / "update.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            data = b"verified update"
            info = tarfile.TarInfo("app.txt")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        for parent in (None, self.temp_dir_path / "custom"):
            with self.subTest(parent=parent):
                client = Client(**self.client_kwargs, extract_dir=parent)
                install = Mock()
                with (
                    patch("tempfile.tempdir", str(self.temp_dir_path)),
                    patch.object(client, "_prepare_new_archive", return_value=archive),
                    patch("builtins.input", return_value="n"),
                ):
                    client._apply_updates(install=install, skip_confirmation=False)
                    install.assert_not_called()
                    previous = client.extract_dir
                    (previous / "stale.txt").write_text("unrelated file")
                    client._apply_updates(install=install, skip_confirmation=True)
                current = install.call_args.kwargs["src_dir"]
                self.assertNotEqual(previous, current)
                self.assertEqual(["app.txt"], [p.name for p in current.iterdir()])
                self.assertEqual(b"verified update", (current / "app.txt").read_bytes())
                self.assertTrue(current.exists())  # async installer still needs it
                if parent is not None:
                    self.assertEqual(parent, current.parent)
                other = Client(**self.client_kwargs, extract_dir=parent)
                with (
                    patch("tempfile.tempdir", str(self.temp_dir_path)),
                    patch.object(other, "_prepare_new_archive", return_value=archive),
                ):
                    other._apply_updates(install=install, skip_confirmation=True)
                self.assertNotIn(other.extract_dir, (previous, current))
                self.assertFalse((other.extract_dir / "stale.txt").exists())

    def test_download_retry_uses_only_current_selection(self):
        client = Client(**self.client_kwargs)
        old = TargetMeta(name="example_app", version="2", is_archive=False)
        new = TargetMeta(name="example_app", version="3")
        client.new_targets = {old: Mock()}
        with patch.object(client, "find_cached_target", return_value="old.patch"):
            self.assertTrue(client._download_updates(progress_hook=None))
        client.new_targets = {new: Mock()}
        with patch.object(client, "find_cached_target", return_value="new.tar.gz"):
            self.assertTrue(client._download_updates(progress_hook=None))
        self.assertEqual(
            {new: pathlib.Path("new.tar.gz")}, client.downloaded_target_files
        )

    def test_failed_refresh_clears_previous_update(self):
        client = self.get_refreshed_client()
        with patch.object(client, "refresh"):
            self.assertIsNotNone(client.check_for_updates())
        client.downloaded_target_files = {Mock(): pathlib.Path("old.patch")}
        with patch.object(
            client, "refresh", side_effect=tuf.api.exceptions.DownloadError("offline")
        ):
            self.assertIsNone(client.check_for_updates())
        self.assertFalse(client.updates_available)
        self.assertEqual({}, client.downloaded_target_files)
        self.assertIsNone(client.new_archive_info)
        self.assertIsNone(client.new_archive_local_path)

    def test_version_comparison(self):
        # verify assumed version hierarchy
        v = packaging.version.Version
        self.assertTrue(
            v("0.0.0") < v("0.1a") < v("0.1b") < v("0.1rc") < v("0.1rc1") < v("0.1")
        )
        self.assertEqual(v("0.1rc"), v("0.1rc0"))


class AuthUrllib3FetcherTests(unittest.TestCase):
    def setUp(self) -> None:
        self.session_auth = {
            "https://example.net": None,
            "https://example.com": ("username", "password"),
            "https://example.org": {"Authorization": "Bearer token"},
            "http://localhost:8000": ("username", "password"),
        }
        # bypass any proxy configured in the environment, so requests reach
        # the mocked PoolManager.urlopen
        self.enterContext(patch.dict(os.environ, {"no_proxy": "*"}))

    def test_init(self):
        # drop-in replacement for default Urllib3Fetcher, without args
        self.assertTrue(AuthUrllib3Fetcher())
        # if authentication is required, specify arg
        fetcher = AuthUrllib3Fetcher(session_auth=self.session_auth)
        self.assertEqual(self.session_auth, fetcher.session_auth)
        # Urllib3Fetcher arguments are passed on
        fetcher = AuthUrllib3Fetcher(socket_timeout=5, chunk_size=10)
        self.assertEqual((5, 10), (fetcher.socket_timeout, fetcher.chunk_size))

    def test_plain_http_basic_auth_warns_without_credentials(self):
        with self.assertLogs("eztuf.client", level="WARNING") as logs:
            AuthUrllib3Fetcher(
                session_auth={"http://example.org": ("user", "secret-password")}
            )
        self.assertIn("unencrypted transport", logs.output[0])
        self.assertNotIn("secret-password", logs.output[0])
        with self.assertNoLogs("eztuf.client", level="WARNING"):
            AuthUrllib3Fetcher(
                session_auth={"http://localhost:8000": ("user", "secret-password")}
            )
            AuthUrllib3Fetcher(
                session_auth={"https://example.org": ("user", "secret-password")}
            )

    def test_auth_headers(self):
        fetcher = AuthUrllib3Fetcher(session_auth=self.session_auth)
        basic = {"Authorization": "Basic dXNlcm5hbWU6cGFzc3dvcmQ="}
        expected = {
            "https://example.net": {},
            "https://example.com": basic,
            "https://example.org": {"Authorization": "Bearer token"},
            "http://localhost:8000": basic,
            "https://unknown.example": {},
        }
        for scheme_and_server, headers in expected.items():
            url = scheme_and_server + "/some/path?query=something"
            with self.subTest(msg=url):
                self.assertEqual(headers, fetcher.auth_headers(url=url))

    def mock_urlopen(self, expected_auth: str | None):
        # answers 401 unless the request carries the expected credentials, and
        # records the headers it received
        received = {}

        def urlopen(manager, _method, _url, **kwargs):
            headers = kwargs.get("headers") or manager.headers
            received.update(headers)
            authorized = headers.get("Authorization") == expected_auth
            return urllib3.HTTPResponse(
                body=io.BytesIO(b'{"authenticated": true}'),
                status=200 if authorized else 401,
                preload_content=False,
            )

        self.enterContext(patch.object(urllib3.PoolManager, "urlopen", urlopen))
        return received

    def test_fetch_basic_auth(self):
        # tufup reached httpbin.org here; the transport is mocked instead
        scheme_and_server = "https://httpbin.org"
        url = f"{scheme_and_server}/basic-auth/me/mypassword"
        received = self.mock_urlopen("Basic bWU6bXlwYXNzd29yZA==")
        fetcher = AuthUrllib3Fetcher(
            session_auth={scheme_and_server: ("me", "mypassword")},
            app_user_agent="example_app",
        )
        self.assertEqual(b'{"authenticated": true}', b"".join(fetcher.fetch(url)))
        # the default User-Agent header is kept next to the credentials
        self.assertTrue(received["User-Agent"].startswith("example_app python-tuf/"))

    def test_fetch_header_auth(self):
        url = "https://example.org/metadata/root.json"
        received = self.mock_urlopen("Bearer token")
        fetcher = AuthUrllib3Fetcher(session_auth=self.session_auth)
        self.assertTrue(b"".join(fetcher.fetch(url)))
        self.assertEqual("Bearer token", received["Authorization"])

    def test_fetch_without_auth(self):
        # servers without credentials get no Authorization header
        url = "https://example.net/metadata/root.json"
        received = self.mock_urlopen("Bearer token")
        fetcher = AuthUrllib3Fetcher(session_auth=self.session_auth)
        with self.assertRaises(tuf.api.exceptions.DownloadHTTPError):
            fetcher.fetch(url)
        self.assertNotIn("Authorization", received)
        self.assertIn("User-Agent", received)

    def test_attach_progress_hook(self):
        mock_hook = Mock()
        bytes_expected = 10
        fetcher = AuthUrllib3Fetcher()
        fetcher.attach_progress_hook(hook=mock_hook, bytes_expected=bytes_expected)
        bytes_new = 1
        bytes_downloaded = 0
        while bytes_downloaded < bytes_expected:
            bytes_downloaded += bytes_new
            fetcher._progress(bytes_new=bytes_new)
            mock_hook.assert_called_with(
                bytes_downloaded=bytes_downloaded, bytes_expected=bytes_expected
            )

    def test__chunks_without_progress_hook(self):
        chunk_size = 10
        chunk_count = 10
        chunks = [b"x" * chunk_size] * chunk_count

        def mock_stream(*_args):
            yield from chunks

        mock_response = Mock(stream=mock_stream, release_conn=Mock())
        fetcher = AuthUrllib3Fetcher()
        fetcher.chunk_size = chunk_size
        # _chunks should work even if attach_progress_hook was not called
        for __ in fetcher._chunks(response=mock_response):
            pass

    def test__chunks_with_progress_hook(self):
        chunk_size = 10
        chunk_count = 10
        chunks = [b"x" * chunk_size] * chunk_count

        def mock_stream(*_args):
            yield from chunks

        mock_response = Mock(stream=mock_stream, release_conn=Mock())
        fetcher = AuthUrllib3Fetcher()
        fetcher.chunk_size = chunk_size
        # test custom progress hook
        mock_hook = Mock()
        bytes_expected = chunk_size * chunk_count
        fetcher.attach_progress_hook(hook=mock_hook, bytes_expected=bytes_expected)
        for __ in fetcher._chunks(response=mock_response):
            pass
        self.assertEqual(chunk_count, mock_hook.call_count)
