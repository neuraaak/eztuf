from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing import Any


# ///////////////////////////////////////////////////////////////
# EZTUF - Platform-specific update installation
# Project: eztuf
# ///////////////////////////////////////////////////////////////
# ///////////////////////////////////////////////////////////////
# IMPORTS
# ///////////////////////////////////////////////////////////////
# Standard library imports
import base64
import logging
import pathlib
import platform
import shutil

# subprocess only starts the install script and restarts the app itself
import subprocess  # nosec B404
import sys
from tempfile import NamedTemporaryFile

# Local imports
from eztuf._utils import remove_path

# ///////////////////////////////////////////////////////////////
# CONSTANTS
# ///////////////////////////////////////////////////////////////

logger = logging.getLogger(__name__)

CURRENT_PLATFORM = platform.system()
ON_WINDOWS = CURRENT_PLATFORM == "Windows"
ON_MAC = CURRENT_PLATFORM == "Darwin"
PLATFORM_SUPPORTED = ON_WINDOWS or ON_MAC
_UNSUPPORTED_PLATFORM = "This platform is not supported."

# Note that robocopy itself also has an option to create a log file,
# viz. `/log:<filename>`, as well as a `/tee` option, but we want to log *all*
# output from the batch file, not just output from the robocopy command.
WIN_LOG_LINES = """
call :log > "{log_file_path}" 2>&1
:log
"""
WIN_ROBOCOPY_OVERWRITE = (
    "/e",  # include subdirectories, even if empty
    "/move",  # deletes files and dirs from source dir after they've been copied
    "/v",  # verbose (show what is going on)
    "/w:2",  # set retry-timeout (default is 30 seconds)
)
WIN_ROBOCOPY_PURGE = "/purge"  # delete all files and dirs in destination folder
WIN_ROBOCOPY_EXCLUDE_FROM_PURGE = "/xf"  # exclude specified paths from purge
# makes batch file delete itself when done (https://stackoverflow.com/a/20333575)
WIN_BATCH_DELETE_SELF = '(goto) 2>nul & del "%~f0"'

# _install_update_win makes sure the following variables are available for
# batch templates:
# {log_lines}, {src_dir}, {dst_dir}, {robocopy_options}, {delete_self}
WIN_BATCH_TEMPLATE = """@echo off
setlocal DisableDelayedExpansion
{log_lines}
echo Moving app files...
robocopy "{src_dir}" "{dst_dir}" {robocopy_options}
echo Done.
{delete_self}
"""
WIN_BATCH_PREFIX = "tufup"
WIN_BATCH_SUFFIX = ".bat"


# ///////////////////////////////////////////////////////////////
# FUNCTIONS
# ///////////////////////////////////////////////////////////////


def install_update(
    src_dir: pathlib.Path | str,
    dst_dir: pathlib.Path | str,
    purge_dst_dir: bool = False,
    exclude_from_purge: list[pathlib.Path | str] | None = None,
    **kwargs: Any,
) -> None:
    """
    Installs update files using platform specific installation script. The
    actual installation script copies the files and folders from `src_dir` to
    `dst_dir`.

    If `purge_dst_dir` is `True`, *ALL* files and folders are deleted from
    `dst_dir` before copying.

    **DANGER**:

    ONLY use `purge_dst_dir=True` if your app is properly installed in its
    own *separate* directory, such as %PROGRAMFILES%\\MyApp.

    DO NOT use `purge_dst_dir=True` if your app executable is running
    directly from a folder that also contains unrelated files or folders,
    such as the Desktop folder or the Downloads folder, because this
    unrelated content would be then also be deleted.

    Individual files and folders can be excluded from purge using e.g.

        exclude_from_purge=['path\\to\\file1', r'"path to\file2"', ...]

    If `purge_dst_dir` is `False`, the `exclude_from_purge` argument is
    ignored.
    """
    if ON_WINDOWS:
        _install_update = _install_update_win
    elif ON_MAC:
        _install_update = _install_update_mac
    else:
        raise RuntimeError(_UNSUPPORTED_PLATFORM)
    return _install_update(
        src_dir=src_dir,
        dst_dir=dst_dir,
        purge_dst_dir=purge_dst_dir,
        exclude_from_purge=exclude_from_purge,
        **kwargs,
    )


def run_bat_as_admin(file_path: pathlib.Path | str) -> bool:
    """
    Request elevation for windows command interpreter (opens UAC prompt) and
    then run the specified .bat file.

    Returns True if successfully started, does not block, can continue after
    calling process exits.
    """
    if sys.platform != "win32":
        raise RuntimeError(_UNSUPPORTED_PLATFORM)
    from ctypes import windll

    parameters = _elevated_batch_parameters(pathlib.Path(file_path).read_bytes())
    # https://docs.microsoft.com/en-us/windows/win32/api/shellapi/nf-shellapi-shellexecutew
    result = windll.shell32.ShellExecuteW(
        None,  # handle to parent window
        "runas",  # verb
        "powershell.exe",  # file on which verb acts
        parameters,
        None,  # working directory (default is cwd)
        1,  # show window normally
    )
    success = result > 32
    if not success:
        logger.error(
            "failed to run batch script as admin (ShellExecuteW returned %s)", result
        )
    return success


# ------------------------------------------------
# PRIVATE HELPERS
# ------------------------------------------------


def _elevated_batch_parameters(content: bytes) -> str:
    # Snapshot before UAC: an unprivileged process must not swap the script
    # while the user is deciding whether to approve elevation.
    payload = base64.b64encode(content).decode("ascii")
    script = r"""
$ErrorActionPreference = 'Stop'
$admins = [System.Security.Principal.SecurityIdentifier]::new('S-1-5-32-544')
$system = [System.Security.Principal.SecurityIdentifier]::new('S-1-5-18')
$acl = [System.Security.AccessControl.DirectorySecurity]::new()
$acl.SetAccessRuleProtection($true, $false)
$acl.SetOwner($admins)
foreach ($sid in @($admins, $system)) {
    $acl.AddAccessRule([System.Security.AccessControl.FileSystemAccessRule]::new(
        $sid, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow'))
}
$dir = Join-Path ([Environment]::GetFolderPath('ProgramFiles')) ([Guid]::NewGuid().ToString())
[IO.Directory]::CreateDirectory($dir, $acl) | Out-Null
try {
    $path = Join-Path $dir 'install.bat'
    $fileAcl = [System.Security.AccessControl.FileSecurity]::new()
    $fileAcl.SetAccessRuleProtection($true, $false)
    $fileAcl.SetOwner($admins)
    foreach ($sid in @($admins, $system)) {
        $fileAcl.AddAccessRule([System.Security.AccessControl.FileSystemAccessRule]::new(
            $sid, 'FullControl', 'Allow'))
    }
    $stream = [IO.FileStream]::new($path, [IO.FileMode]::CreateNew,
        [System.Security.AccessControl.FileSystemRights]::Write,
        [IO.FileShare]::None, 4096, [IO.FileOptions]::None, $fileAcl)
    try {
        $bytes = [Convert]::FromBase64String('PAYLOAD')
        $stream.Write($bytes, 0, $bytes.Length)
    } finally {
        $stream.Dispose()
    }
    & (Join-Path ([Environment]::GetFolderPath('System')) 'cmd.exe') /d /v:off /c $path
} finally {
    [IO.Directory]::Delete($dir, $true)
}
""".replace("PAYLOAD", payload)
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    return f"-NoProfile -NonInteractive -EncodedCommand {encoded}"


def _batch_path(path: pathlib.Path | str) -> str:
    value = str(path)
    if any(character in value for character in ("%", '"', "\r", "\n", "\0")):
        raise ValueError(f"Unsupported character in batch path: {value!r}")
    return value


def _robocopy_options(
    purge_dst_dir: bool,
    exclude_from_purge: list[pathlib.Path | str] | None,
    robocopy_options_override: list[str] | None,
) -> list[str]:
    """Collect the robocopy options for _install_update_win."""
    if robocopy_options_override is not None:
        # empty list [] simply clears all options
        return robocopy_options_override
    robocopy_options: list[str] = list(WIN_ROBOCOPY_OVERWRITE)
    if purge_dst_dir:
        robocopy_options.append(WIN_ROBOCOPY_PURGE)
        if exclude_from_purge:
            robocopy_options.append(WIN_ROBOCOPY_EXCLUDE_FROM_PURGE)
            robocopy_options.extend(
                f'"{_batch_path(path)}"' for path in exclude_from_purge
            )
    return robocopy_options


def _install_update_win(
    src_dir: pathlib.Path | str,
    dst_dir: pathlib.Path | str,
    purge_dst_dir: bool,
    exclude_from_purge: list[pathlib.Path | str] | None,
    as_admin: bool = False,
    batch_template: str = WIN_BATCH_TEMPLATE,
    batch_template_extra_kwargs: dict | None = None,
    log_file_name: str | None = None,
    robocopy_options_override: list[str] | None = None,
    process_creation_flags: int | None = None,
    **kwargs: Any,  # noqa
) -> None:
    """
    Create a batch script that moves files from src to dst, then run the
    script in a new console, and exit the current process.

    The script is created in a default temporary directory, and deletes
    itself when done.

    The `as_admin` option opens UAC and copies a snapshot of the script into
    an administrator-only directory before running it. The extracted update
    files must still be protected by the calling application against local
    modification while elevation is pending.

    The `batch_template` option allows specification of custom batch-file
    content. This may be in the form of a template string, as in the default
    `WIN_BATCH_TEMPLATE`, or it may be a ready-made string without any
    template variables. The following default template variables are
    available for use in the custom template, although their use is optional:
    {log_lines}, {src_dir}, {dst_dir}, {robocopy_options}, {delete_self}.
    Custom template variables can be used as well, in which case you'll need
    to specify `batch_template_extra_kwargs`.

    The `batch_template_extra_kwargs` options allows specification of
    *custom* template variables (in addition to the default ones, which are
    always available). It accepts a dict, with keys matching the *custom*
    template variable names specified in the `batch_template`.

    The `log_file_name` option will log the output of the install script to a
    file in the `dst_dir`.

    The `robocopy_options_override` option allows options for [robocopy][1]
    to be overridden completely. It accepts a list of option strings. This
    will cause the purge arguments to be ignored as well.

    The `process_creation_flags` option allows users to override creation flags for
    the subprocess call that runs the batch script. For example, one could specify
    `subprocess.CREATE_NO_WINDOW` to prevent a window from opening. See [2] and [3]
    for details.

    [1]: https://docs.microsoft.com/en-us/windows-server/administration/windows-commands/robocopy
    [2]: https://docs.python.org/3/library/subprocess.html#windows-constants
    [3]: https://learn.microsoft.com/en-us/windows/win32/procthread/process-creation-flags
    """
    if batch_template_extra_kwargs is None:
        batch_template_extra_kwargs = {}
    options_str = " ".join(
        _robocopy_options(
            purge_dst_dir=purge_dst_dir,
            exclude_from_purge=exclude_from_purge,
            robocopy_options_override=robocopy_options_override,
        )
    )
    # handle batch file output logging
    log_lines = ""
    if log_file_name:
        log_file_path = pathlib.Path(dst_dir) / log_file_name
        log_lines = WIN_LOG_LINES.format(log_file_path=_batch_path(log_file_path))
        logger.info("logging install script output to %s", log_file_path)
    # write temporary batch file (NOTE: The file is placed in the system
    # default temporary dir, but the file is not removed automatically. So,
    # either the batch file should self-delete when done, or it should be
    # deleted by some other means, because windows does not clean the temp
    # dir automatically.)
    script_content = batch_template.format(
        src_dir=_batch_path(src_dir),
        dst_dir=_batch_path(dst_dir),
        robocopy_options=options_str,
        log_lines=log_lines,
        delete_self=WIN_BATCH_DELETE_SELF,
        **batch_template_extra_kwargs,
    )
    logger.debug("writing windows batch script:\n%s", script_content)
    with NamedTemporaryFile(
        mode="w", prefix=WIN_BATCH_PREFIX, suffix=WIN_BATCH_SUFFIX, delete=False
    ) as temp_file:
        temp_file.write(script_content)
    logger.debug("temporary batch script created: %s", temp_file.name)
    script_path = pathlib.Path(temp_file.name).resolve()
    logger.debug("starting script in new console: %s", script_path)
    # start the script in a separate process, non-blocking
    if as_admin:
        logger.debug("as admin")
        try:
            if not run_bat_as_admin(file_path=script_path):
                raise RuntimeError("Administrator installation was not started")
        finally:
            script_path.unlink(missing_ok=True)
    else:
        # by default we create a new console with window, but user can override this
        # using the process_creation_flags argument
        if process_creation_flags is None:
            if sys.platform != "win32":
                raise RuntimeError(_UNSUPPORTED_PLATFORM)
            process_creation_flags = subprocess.CREATE_NEW_CONSOLE
        else:
            logger.debug("using custom process creation flags")
        # we use Popen() instead of run(), because the latter blocks execution
        # the script was written above, from the install paths of the caller
        subprocess.Popen(  # nosec B603
            [script_path], creationflags=process_creation_flags
        )
    logger.debug("exiting")
    # exit current process
    sys.exit(0)


def _install_update_mac(
    src_dir: pathlib.Path | str,
    dst_dir: pathlib.Path | str,
    purge_dst_dir: bool,
    exclude_from_purge: list[pathlib.Path | str] | None,
    symlinks: bool = False,
    **kwargs: Any,
) -> None:
    """
    The symlinks arg is passed on to shutil.copytree()

    [1]: https://docs.python.org/3/library/shutil.html#shutil.copytree
    """
    # todo: implement as_admin and debug kwargs for mac
    logger.debug("Kwargs not used: %s", kwargs)
    if purge_dst_dir:
        exclude_from_purge = (
            [  # enforce path objects
                pathlib.Path(item) for item in exclude_from_purge
            ]
            if exclude_from_purge
            else []
        )
        logger.debug("Purging content of %s", dst_dir)
        for path in pathlib.Path(dst_dir).iterdir():
            if path not in exclude_from_purge:
                remove_path(path=path)
    logger.debug("Moving content of %s to %s.", src_dir, dst_dir)
    shutil.copytree(src_dir, dst_dir, dirs_exist_ok=True, symlinks=symlinks)
    # Note: the src_dir is typically a temporary directory, but we'll clear
    # it anyway just to be consistent with the windows implementation
    for path in pathlib.Path(src_dir).iterdir():
        remove_path(path=path)
    logger.debug("Restarting application, running %s.", sys.executable)
    # restart the running interpreter (or frozen app): no user input involved
    subprocess.Popen([sys.executable])  # nosec B603
    sys.exit(0)
