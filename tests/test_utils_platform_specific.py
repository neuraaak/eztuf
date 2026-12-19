# ///////////////////////////////////////////////////////////////
# EZTUF - Tests for the platform-specific installation
# Project: eztuf
# ///////////////////////////////////////////////////////////////

# ///////////////////////////////////////////////////////////////
# IMPORTS
# ///////////////////////////////////////////////////////////////
# Standard library imports
import base64
import os
import pathlib
import subprocess
import sys
import tempfile
import textwrap
import unittest
from getpass import getuser
from time import sleep
from unittest.mock import patch

import pytest

# Local imports
import eztuf._utils.platform_specific as ps
from eztuf._utils.platform_specific import (
    ON_MAC,
    ON_WINDOWS,
    PLATFORM_SUPPORTED,
    WIN_BATCH_PREFIX,
    WIN_BATCH_SUFFIX,
    run_bat_as_admin,
)
from tests import BASE_DIR, TempDirTestCase

# ///////////////////////////////////////////////////////////////
# CONSTANTS
# ///////////////////////////////////////////////////////////////

_reason_platform_not_supported = (
    "install_update() is only actively supported on windows and mac"
)

DUMMY_APP_CONTENT = f"""
import subprocess
import sys
sys.path.append('{(BASE_DIR.parent / "src").as_posix()}')
from eztuf._utils.platform_specific import install_update
install_update(src_dir=sys.argv[1], dst_dir=sys.argv[2], {{extra_kwargs_str}})
"""

ON_GITHUB = os.getenv("GITHUB_ACTIONS")
TEST_RUNAS = os.getenv("TEST_RUNAS")


# ///////////////////////////////////////////////////////////////
# HELPER FUNCTIONS
# ///////////////////////////////////////////////////////////////


def batch_file_exists():
    """
    Checks if any tufup batch files remain in the system temporary directory.

    BEWARE: If a batch file does not remove itself successfully even once,
    this function will keep returning True, until the batch file is removed
    manually from the system temp dir (see print statement below). Windows
    does not clear the temp dirs automatically.
    """
    system_temp_dir = pathlib.Path(tempfile.gettempdir())
    print(f"system temp dir: {system_temp_dir}")
    return any(
        path.name.startswith(WIN_BATCH_PREFIX) and path.name.endswith(WIN_BATCH_SUFFIX)
        for path in system_temp_dir.iterdir()
        if path.is_file()
    )


# ///////////////////////////////////////////////////////////////
# TESTS
# ///////////////////////////////////////////////////////////////


@pytest.mark.integration
class UtilsTests(TempDirTestCase):
    def setUp(self) -> None:
        super().setUp()
        # create src dir with dummy app file, and dst dir with stale subdir
        # and a file that must be excluded from purge
        test_dir = self.temp_dir_path / "tufup_tests"
        self.src_dir = test_dir / "src"
        self.src_subdir = self.src_dir / "new"
        self.src_subdir.mkdir(parents=True)
        self.dst_dir = test_dir / "dst"
        self.dst_subdir = self.dst_dir / "stale"
        self.dst_subdir.mkdir(parents=True)
        (self.dst_subdir / "stale.file").touch()
        self.keep_file_path = self.dst_dir / "keep.file"
        self.keep_file_path.touch()
        self.keep_file_str = str(self.keep_file_path).replace("\\", "\\\\")
        self.src_file_name = "dummy_app.py"
        self.src_file_path = self.src_dir / self.src_file_name

    def run_dummy_app(self, extra_kwargs_strings):
        # write dummy app content to file
        dummy_app_content = DUMMY_APP_CONTENT.format(
            extra_kwargs_str=", ".join(extra_kwargs_strings),
        )
        print(dummy_app_content)
        self.src_file_path.write_text(dummy_app_content)
        # run the dummy app in a separate process, which, in turn, will run
        # another process that moves the file
        completed_process = subprocess.run(
            [sys.executable, self.src_file_path, self.src_dir, self.dst_dir]
        )
        print(sys.executable)
        completed_process.check_returncode()
        if ON_WINDOWS:
            # allow some time for the batch file to complete (the batch file
            # waits a few seconds, so we have to wait longer)
            sleep(3)

    @unittest.skipIf(
        condition=ON_GITHUB or not TEST_RUNAS or not ON_WINDOWS,
        reason="windows only, requires user interaction",
    )
    def test_run_bat_as_admin(self):
        output_path = self.temp_dir_path / "output.txt"
        bat_path = self.temp_dir_path / "tell_me_who_i_am.bat"
        bat_path.write_text(f'whoami > "{output_path}"\ntimeout /t -1')
        # NOTE: this will open a UAC prompt (User Access Control)
        self.assertTrue(run_bat_as_admin(file_path=bat_path))
        # doesn't block, so we'll pause for a while
        sleep(1)
        self.assertTrue(output_path.exists())
        output = output_path.read_text()
        current_user = getuser()
        print(f"bat file runs as: {output}")
        print(f"current user: {current_user}")
        self.assertTrue(len(output))
        self.assertNotIn(current_user, output)

    @unittest.skipIf(condition=not ON_MAC, reason="macOS only")
    def test_install_update_macos_symlinks(self):
        with patch.object(ps, "_install_update_mac") as mock_install_update_mac:
            ps.install_update(src_dir="", dst_dir="")
            self.assertNotIn("symlinks", mock_install_update_mac.call_args.kwargs)
            ps.install_update(src_dir="", dst_dir="", symlinks=True)
            self.assertTrue(mock_install_update_mac.call_args.kwargs["symlinks"])

    @unittest.skipIf(
        condition=not PLATFORM_SUPPORTED, reason=_reason_platform_not_supported
    )
    def test_install_update_no_purge(self):
        extra_kwargs_strings = []
        if ON_WINDOWS:
            extra_kwargs_strings.extend(
                # unknown_kwarg reproduces issue #126
                ["as_admin=False", "log_file_name=None", "unknown_kwarg=True"]
            )
        # run the dummy app in a separate process
        self.run_dummy_app(extra_kwargs_strings=extra_kwargs_strings)
        # ensure file has been moved from src to dst
        self.assertTrue(any(self.dst_dir.iterdir()))
        self.assertTrue((self.dst_dir / self.src_file_name).exists())
        # new empty subdir has been moved as well
        self.assertTrue((self.dst_dir / self.src_subdir.name).exists())
        # original src file no longer exists
        self.assertFalse(self.src_file_path.exists())
        # stale dst content must still be present
        self.assertTrue(self.dst_subdir.exists())
        # file to keep must still be present
        self.assertTrue(self.keep_file_path.exists())
        # the batch file itself should have been removed
        self.assertFalse(batch_file_exists())

    @unittest.skipIf(
        condition=not PLATFORM_SUPPORTED, reason=_reason_platform_not_supported
    )
    def test_install_update_purge(self):
        extra_kwargs_strings = [
            "purge_dst_dir=True",
            f'exclude_from_purge=["{self.keep_file_str}"]',
        ]
        if ON_WINDOWS:
            extra_kwargs_strings.extend(["as_admin=False", "log_file_name=None"])
        # run the dummy app in a separate process
        self.run_dummy_app(extra_kwargs_strings=extra_kwargs_strings)
        # ensure file has been moved from src to dst
        self.assertTrue(any(self.dst_dir.iterdir()))
        self.assertTrue((self.dst_dir / self.src_file_name).exists())
        # new empty subdir has been moved as well
        self.assertTrue((self.dst_dir / self.src_subdir.name).exists())
        # original src file no longer exists
        self.assertFalse(self.src_file_path.exists())
        # stale dst content has been removed (robocopy /purge)
        self.assertFalse(self.dst_subdir.exists())
        # file to keep must still be present
        self.assertTrue(self.keep_file_path.exists())

    @unittest.skipIf(condition=not ON_WINDOWS, reason="robocopy is windows only")
    def test_install_update_robocopy_options_override(self):
        extra_kwargs_strings = [
            "as_admin=False",
            "log_file_name=None",
            "robocopy_options_override=[]",
        ]
        # run the dummy app in a separate process
        self.run_dummy_app(extra_kwargs_strings=extra_kwargs_strings)
        # ensure file has been copied from src to dst
        self.assertTrue(any(self.dst_dir.iterdir()))
        self.assertTrue((self.dst_dir / self.src_file_name).exists())
        # new subdir has not been copied
        self.assertFalse((self.dst_dir / self.src_subdir.name).exists())
        # original src file still exists
        self.assertTrue(self.src_file_path.exists())
        # stale dst content must still be present
        self.assertTrue(self.dst_subdir.exists())
        # file to keep must still be present
        self.assertTrue(self.keep_file_path.exists())

    @unittest.skipIf(
        condition=not ON_WINDOWS, reason="install.log file is windows only"
    )
    def test_install_update_log_file(self):
        log_file_name = "install.log"
        extra_kwargs_strings = [
            "as_admin=False",
            f'log_file_name="{log_file_name}"',
            "robocopy_options_override=[]",
        ]
        # run the dummy app in a separate process
        self.run_dummy_app(extra_kwargs_strings=extra_kwargs_strings)
        # a log file should exist
        log_file_path = self.dst_dir / log_file_name
        self.assertTrue(log_file_path.exists())
        log_file_content = log_file_path.read_text()
        self.assertTrue(log_file_content)

    @unittest.skipIf(
        condition=not ON_WINDOWS, reason="process_creation_flags is for windows only"
    )
    def test_install_update_process_creation_flags(self):
        # the log file is only used to verify that the batch file has run successfully
        log_file_name = "install.log"
        extra_kwargs_strings = [
            "process_creation_flags=subprocess.CREATE_NO_WINDOW",
            f'log_file_name="{log_file_name}"',
        ]
        # run the dummy app in a separate process
        self.run_dummy_app(extra_kwargs_strings=extra_kwargs_strings)
        # a log file should exist
        log_file_path = self.dst_dir / log_file_name
        self.assertTrue(log_file_path.read_text())

    @unittest.skipIf(
        condition=not ON_WINDOWS, reason="windows batch files are windows only"
    )
    def test_install_update_custom_batch_template(self):
        custom_content = "some custom text"
        custom_file_path = self.temp_dir_path / "test.txt"
        # a custom batch template that ignores most of the default template
        # variables and adds some custom variables
        custom_batch_template = textwrap.dedent(
            """
            echo {custom_content}> "{custom_file_path}"
            {delete_self}
            """
        )
        extra_kwargs_strings = [
            f'batch_template="""{custom_batch_template}"""',
            f'batch_template_extra_kwargs=dict(custom_content="{custom_content}", custom_file_path=r"{custom_file_path}")',
        ]
        # run the dummy app in a separate process
        self.run_dummy_app(extra_kwargs_strings=extra_kwargs_strings)
        # batch file should have created a file with specified content
        self.assertTrue(custom_file_path.exists())
        custom_file_content = custom_file_path.read_text()
        self.assertIn(custom_content, custom_file_content)
        # the batch file itself should have been removed
        self.assertFalse(batch_file_exists())


class BatchSafetyTests(unittest.TestCase):
    def test_batch_paths_and_exclusions(self):
        self.assertEqual("my app & files!", ps._batch_path("my app & files!"))
        options = ps._robocopy_options(True, ["my app/keep file"], None)
        self.assertIn('"my app/keep file"', options)
        for path in ("bad%PATH%", 'bad"name', "bad\ncommand", "bad\rcommand", "bad\0"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                ps._batch_path(path)
        self.assertIn("DisableDelayedExpansion", ps.WIN_BATCH_TEMPLATE)

    def test_elevation_uses_snapshot_and_protected_directory(self):
        content = b"echo original script"
        parameters = ps._elevated_batch_parameters(content)
        script = base64.b64decode(parameters.split()[-1]).decode("utf-16le")
        self.assertIn(base64.b64encode(content).decode(), script)
        self.assertIn("SetAccessRuleProtection($true, $false)", script)
        self.assertIn("$acl.SetOwner($admins)", script)
        self.assertIn("$fileAcl.SetOwner($admins)", script)
        self.assertIn("[IO.FileMode]::CreateNew", script)
        self.assertIn("[IO.Directory]::CreateDirectory($dir, $acl)", script)
        self.assertIn("/d /v:off /c $path", script)
        self.assertIn("GetFolderPath('ProgramFiles')", script)

    def test_elevation_failure_does_not_exit_successfully(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(tempfile, "tempdir", directory),
            patch.object(ps, "run_bat_as_admin", return_value=False),
            self.assertRaisesRegex(RuntimeError, "not started"),
        ):
            ps._install_update_win("source", "destination", False, None, as_admin=True)

    def test_run_as_admin_passes_inline_snapshot(self):
        from unittest.mock import Mock

        windll = Mock()
        windll.shell32.ShellExecuteW.return_value = 33
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / "installer.bat"
            path.write_bytes(b"echo original")
            with (
                patch.object(sys, "platform", "win32"),
                patch("ctypes.windll", windll, create=True),
            ):
                self.assertTrue(ps.run_bat_as_admin(path))
            args = windll.shell32.ShellExecuteW.call_args.args
            self.assertEqual("runas", args[1])
            self.assertEqual("powershell.exe", args[2])
            self.assertNotIn(str(path), args[3])
            script = base64.b64decode(args[3].split()[-1]).decode("utf-16le")
            self.assertIn(base64.b64encode(b"echo original").decode(), script)

    def test_generated_batch_quotes_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(tempfile, "tempdir", directory),
                patch.object(ps.subprocess, "Popen") as start,
                self.assertRaises(SystemExit),
            ):
                ps._install_update_win(
                    src_dir="source & files",
                    dst_dir="destination files",
                    purge_dst_dir=True,
                    exclude_from_purge=["keep file"],
                    log_file_name="install log.txt",
                    process_creation_flags=0,
                )
            script = pathlib.Path(start.call_args.args[0][0]).read_text()
            self.assertIn('robocopy "source & files" "destination files"', script)
            self.assertIn('/xf "keep file"', script)
            self.assertIn('"destination files', script)


class MacInstallerTests(TempDirTestCase):
    def test_copy_and_purge_without_launching_an_application(self):
        for purge in (False, True):
            with self.subTest(purge=purge):
                source = self.temp_dir_path / f"source-{purge}"
                destination = self.temp_dir_path / f"destination-{purge}"
                (source / "nested").mkdir(parents=True)
                (source / "nested" / "new.txt").write_text("new content")
                destination.mkdir()
                stale = destination / "stale"
                stale.mkdir()
                (stale / "old.txt").write_text("stale content")
                keep = destination / "keep.txt"
                keep.write_text("user settings")
                with (
                    patch.object(ps.subprocess, "Popen") as start,
                    patch.object(
                        ps.sys, "exit", side_effect=SystemExit(0)
                    ) as exit_process,
                    self.assertRaises(SystemExit) as exited,
                ):
                    ps._install_update_mac(source, destination, purge, [str(keep)])
                self.assertEqual(0, exited.exception.code)
                exit_process.assert_called_once_with(0)
                start.assert_called_once_with([sys.executable])
                self.assertEqual(
                    "new content", (destination / "nested" / "new.txt").read_text()
                )
                self.assertEqual("user settings", keep.read_text())
                self.assertEqual(not purge, stale.exists())
                self.assertEqual([], list(source.iterdir()))

    def test_symlink_option_is_forwarded_without_restarting(self):
        with (
            patch.object(ps.shutil, "copytree") as copy,
            patch.object(pathlib.Path, "iterdir", return_value=iter([])),
            patch.object(ps.subprocess, "Popen"),
            self.assertRaises(SystemExit),
        ):
            ps._install_update_mac("source", "destination", False, None, symlinks=True)
        copy.assert_called_once_with(
            "source", "destination", dirs_exist_ok=True, symlinks=True
        )

    def test_copy_failure_does_not_restart_or_exit(self):
        with (
            patch.object(ps.shutil, "copytree", side_effect=OSError("disk full")),
            patch.object(ps.subprocess, "Popen") as start,
            patch.object(ps.sys, "exit") as exit_process,
            self.assertRaisesRegex(OSError, "disk full"),
        ):
            ps._install_update_mac("source", "destination", False, None)
        start.assert_not_called()
        exit_process.assert_not_called()
