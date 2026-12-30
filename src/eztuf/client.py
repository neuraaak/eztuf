# ///////////////////////////////////////////////////////////////
# EZTUF - Update client
# Project: eztuf
# ///////////////////////////////////////////////////////////////

"""
Update client: check for, download and install application updates.

The client is a python-tuf `Updater`, so every downloaded file is verified
against signed repository metadata before it is used. Ported from tufup 0.9.0
(MIT License, Copyright (c) 2022 Dennis).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping
    from typing import Any

    from packaging.version import Version

    from eztuf.types import (
        GuiBackground,
        GuiButtons,
        GuiLanguage,
        GuiLayout,
        Installer,
        Theme,
    )


# ///////////////////////////////////////////////////////////////
# IMPORTS
# ///////////////////////////////////////////////////////////////
# Standard library imports
import logging
import pathlib
import shutil
import tempfile
import zipfile
from copy import deepcopy
from functools import partial
from urllib import parse

# Third-party imports
import tuf.ngclient
import urllib3
from tuf.api.exceptions import DownloadError, UnsignedMetadataError
from tuf.api.metadata import Targets
from tuf.ngclient import Urllib3Fetcher
from urllib3.util import parse_url

# Local imports
from eztuf._utils.platform_specific import install_update
from eztuf.common import KEY_REQUIRED, Patcher, TargetMeta
from eztuf.exceptions import RepositoryError, UpdateError
from eztuf.updater import install_gui_update

# ///////////////////////////////////////////////////////////////
# CONSTANTS
# ///////////////////////////////////////////////////////////////

logger = logging.getLogger(__name__)


def __getattr__(name: str) -> Any:
    if name == "DEFAULT_EXTRACT_DIR":
        import warnings

        warnings.warn(
            "DEFAULT_EXTRACT_DIR is unused; pass extract_dir explicitly",
            DeprecationWarning,
            stacklevel=2,
        )
        return pathlib.Path(tempfile.gettempdir()) / "tufup"
    raise AttributeError(name)


SUFFIX_FAILED = ".failed"
# do full update if patch-size/full-size > MAX_SIZE_RATIO
MAX_SIZE_RATIO = 0.8


# ///////////////////////////////////////////////////////////////
# CLASSES
# ///////////////////////////////////////////////////////////////


class Client(tuf.ngclient.Updater):
    """
    Application update client, built on the python-tuf `Updater`.

    Typical use: create the client with the current app version and the
    repository URLs, call `check_for_updates()`, then
    `download_and_apply_update()`. Updates are applied from patches when
    their total size is small enough, otherwise from the full archive.
    """

    # ///////////////////////////////////////////////////////////////
    # INIT
    # ///////////////////////////////////////////////////////////////

    # always set by __init__ (optional in Updater)
    target_dir: str
    _fetcher: AuthUrllib3Fetcher

    def __init__(
        self,
        app_name: str,
        app_install_dir: pathlib.Path,
        current_version: str,
        metadata_dir: pathlib.Path,
        metadata_base_url: str,
        target_dir: pathlib.Path,
        target_base_url: str,
        extract_dir: pathlib.Path | None = None,
        refresh_required: bool = False,
        session_auth: dict[str, tuple[str, str] | Mapping[str, str] | None]
        | None = None,
        bootstrap: bytes | None = None,
        **kwargs: Any,
    ) -> None:
        """
        Initialize the client and load the trusted root metadata.

        `bootstrap` is the content of the root metadata file shipped with the
        application (any version, typically `1.root.json`). It is the trust
        anchor: newer root versions are taken from the local cache or
        downloaded, and must be signed by the previous ones. Passing it is
        recommended, because a root.json file in `metadata_dir` can be
        modified by anything that can write there.

        If `bootstrap` is `None` (the default, as in tufup), the trusted root
        is read from `root.json` in `metadata_dir`, which the application must
        put there before the first update.

        `extract_dir`, when provided, is the parent for a fresh extraction
        directory per installation attempt. `self.extract_dir` then points to
        that directory, which is passed to the installer as `src_dir`.

        Note that python-tuf replaces `metadata_dir/root.json` with a link to
        `metadata_dir/root_history/<version>.root.json` on initialization.
        """
        super().__init__(
            metadata_dir=str(metadata_dir),
            metadata_base_url=metadata_base_url,
            target_dir=str(target_dir),
            target_base_url=target_base_url,
            fetcher=AuthUrllib3Fetcher(session_auth=session_auth),
            bootstrap=bootstrap,
            **kwargs,
        )
        self.app_install_dir = app_install_dir
        self.extract_dir = extract_dir
        self._extract_dir_parent = extract_dir
        self.refresh_required = refresh_required
        self.current_archive = TargetMeta(name=app_name, version=current_version)
        self.current_archive_local_path = target_dir / self.current_archive.path
        self.new_archive_local_path: pathlib.Path | None = None
        self.new_archive_info: tuf.ngclient.TargetFile | None = None
        self.new_targets: dict[TargetMeta, tuf.ngclient.TargetFile] | None = None
        self.downloaded_target_files = {}

    # ///////////////////////////////////////////////////////////////
    # PROPERTIES
    # ///////////////////////////////////////////////////////////////

    @property
    def trusted_target_metas(self) -> list[TargetMeta]:
        """
        Return a list of available trusted targets, as TargetMeta objects.

        This is convenient because TargetMeta objects can be sorted by version.
        """
        _trusted_target_metas = []
        trusted_targets = self._trusted_targets()
        if trusted_targets:
            _trusted_target_metas = [
                TargetMeta(target_path=key, custom=target.custom)
                for key, target in trusted_targets.targets.items()
            ]
            logger.debug("%s TargetMeta objects created", len(_trusted_target_metas))
        else:
            logger.warning("targets metadata not found")
        return _trusted_target_metas

    @property
    def updates_available(self) -> bool:
        """Tell whether `check_for_updates()` found new targets."""
        if self.new_targets is None:
            logger.warning("Please call check_for_updates first.")
            return False
        else:
            return len(self.new_targets) > 0

    # ///////////////////////////////////////////////////////////////
    # PUBLIC METHODS
    # ///////////////////////////////////////////////////////////////

    def get_targetinfo(
        self, target_path: str | TargetMeta
    ) -> tuf.ngclient.TargetFile | None:
        """Extend Updater.get_targetinfo to handle TargetMeta input args."""
        if isinstance(target_path, TargetMeta):
            target_path = target_path.target_path_str
        return super().get_targetinfo(target_path=target_path)

    def download_and_apply_update(
        self,
        skip_confirmation: bool = False,
        confirm: Callable[[str], bool] | None = None,
        install: Installer | None = None,
        progress_hook: Callable[..., None] | None = None,
        gui: bool = False,
        gui_theme: Theme = "system",
        gui_accent: str = "#6C63FF",
        gui_fallback: bool = True,
        restart_command: list[str] | None = None,
        gui_language: GuiLanguage = "system",
        gui_buttons: GuiButtons = "rounded",
        gui_icon: str | pathlib.Path | None = None,
        gui_background: GuiBackground = "plain",
        gui_layout: GuiLayout = "classic",
        **kwargs: Any,
    ) -> bool:
        """
        Download and apply available updates.

        Return True when installation is handed off, or False when no update
        is available or confirmation is declined. Raise UpdateError on failure.
        Closing the native GUI before confirmation also returns False.
        The default installer may exit the application after handoff.

        Note that `check_for_updates` must be called first.

        Set `gui=True` for the standalone Rust installer. Python still verifies
        and extracts targets first; the GUI confirms installation and waits for
        this process to exit before copying. Call from the main thread. The
        historical installer remains the default and is a startup-only fallback
        unless `gui_fallback=False`. `skip_confirmation=True` starts the GUI
        installation automatically. By default the GUI restarts the application
        with its invocation arguments and current working directory. Pass a
        complete `restart_command` argv list to override it, or [] to disable
        restart. Frozen apps retain their application arguments; Python
        invocations retain interpreter options, scripts and -m/-c entry points.

        The `gui_*` options only change the appearance of the window. Theme and
        accent are passed through. `gui_language` is "en", "fr" or "system"
        (English when there is no translation). `gui_buttons` is "rounded",
        "pill" or "square". `gui_icon` is a PNG or ICO file shown instead of the
        application's initial. `gui_background` is "plain", "cubes", "data",
        "matrix", "ripple", "contours", "circuit" or "orbits". `gui_layout` is
        "classic", "centered", "split" or "compact", a notification in the top
        right corner of the screen.

        This downloads the files found by `check_for_updates`, applies any
        patches, and extracts the resulting archive to the `extract_dir`. At
        that point, the update is ready to be installed (i.e. moved into
        place). This is done by calling `install` with the specified `**kwargs`.

        The default `install` callable moves the content of `extract_dir` to
        `app_install_dir`, and exits the application (not necessarily in that
        order).

        The **kwargs are passed on to the 'install' callable

        The default `install` callable accepts two additional arguments:

            `purge_dst_dir` (default False): if True, *ALL* content will be
            deleted from the `app_install_dir`

            `exclude_from_purge` (default None): list of paths to exclude
            from purge

            **DANGER**: Only set `purge_dst_dir=True` if your app is
            installed in its own separate directory, otherwise this will
            cause unrelated files and folders to be deleted.
        """
        if gui and install is not None:
            raise ValueError(
                "gui=True and a custom install callable are mutually exclusive"
            )
        if gui:
            install = partial(
                install_gui_update,
                theme=gui_theme,
                accent=gui_accent,
                language=gui_language,
                buttons=gui_buttons,
                icon=gui_icon,
                background=gui_background,
                layout=gui_layout,
                app_name=self.current_archive.name or "Application",
                current_version=str(self.current_archive.version),
                new_version=str(
                    TargetMeta(target_path=self.new_archive_local_path).version
                )
                if self.new_archive_local_path
                else "",
                auto_start=skip_confirmation,
                restart_command=restart_command,
                fallback=install_update if gui_fallback else None,
                confirm=confirm,
            )
        elif install is None:
            install = install_update
        if not self.updates_available:
            return False
        try:
            if not self._download_updates(progress_hook=progress_hook):
                raise UpdateError("Not all update targets were downloaded")
            return self._apply_updates(
                install=install,
                skip_confirmation=skip_confirmation or gui,
                confirm=confirm,
                **kwargs,
            )
        except UpdateError:
            raise
        except Exception as error:
            raise UpdateError(f"Update failed: {error}") from error

    def check_for_updates(
        self,
        pre: str | None = None,
        patch: bool = True,
        ignore_required: bool = False,
    ) -> TargetMeta | None:
        """
        Check if any updates are available, based on current app version.

        Returns latest archive meta, if a new archive is found.
        Raises RepositoryError if refreshing metadata fails and refresh_required
        is True. Otherwise a refresh failure returns None.

        Final releases are always included. Pre-releases are excluded by
        default. If `pre` is specified, pre-releases are included, down to
        the specified level. Pre-release identifiers follow the PEP440
        specification, i.e. 'a', 'b', or 'rc', for alpha, beta, and release
        candidate, respectively.

        If `patch` is `False`, a full update is enforced.

        If a new release is marked as "required" (in its custom metadata) this
        release will take precedence over any non-required releases, *even* if the
        latter are newer. This may be useful e.g. in case of a configuration change.
        These "required" releases should be rare, and should preferably be avoided.
        However, in the exceedingly rare event that there *are* "required" updates,
        yet the user wants to treat them as non-required, they can specify
        `ignore_required=True`.
        """
        self.new_targets = {}
        self.new_archive_info = None
        self.new_archive_local_path = None
        self.downloaded_target_files = {}
        # invalid pre-release specifiers are ignored, with a warning
        pre_map = {"a": "abrc", "b": "brc", "rc": "rc"}
        prereleases = pre_map.get(pre or "", "")
        if pre and not prereleases:
            logger.warning('ignoring invalid pre-release specifier: "%s"', pre)
        # refresh top-level metadata (root -> timestamp -> snapshot -> targets)
        try:
            self.refresh()
        except (DownloadError, UnsignedMetadataError) as e:
            logger.warning("Cannot refresh metadata: %s", e)
            if self.refresh_required:
                raise RepositoryError(f"Required metadata refresh failed: {e}") from e
            return None
        # check for new target files (archives and patches)
        logger.debug("current archive: %s", self.current_archive.filename)
        all_new_targets: dict[TargetMeta, tuf.ngclient.TargetFile] = {}
        for target_meta in self.trusted_target_metas:
            if (
                target_meta.name == self.current_archive.name
                and target_meta.version is not None
                and self.current_archive.version is not None
                and target_meta.version > self.current_archive.version
            ):
                target_file = self.get_targetinfo(target_meta)
                # trusted_target_metas lists trusted targets, so this is found
                if target_file is not None:
                    all_new_targets[target_meta] = target_file
        logger.debug("%s new *targets* found", len(all_new_targets))
        # determine latest archive, filtered by the specified pre-release level
        new_archives = {
            target_meta: target_file
            for target_meta, target_file in all_new_targets.items()
            if target_meta.is_archive
            and _is_allowed_release(target_meta.version, prereleases)
        }
        new_archive_meta = None
        if new_archives:
            logger.debug("%s new *archives* found", len(new_archives))
            # the "latest" archive is typically just the last one in the sorted list
            # of new archives, except when there are new "required" archives,
            # in which case we must update to the first "required" archive encountered
            sorted_archives = sorted(new_archives)
            required_archives = [
                archive_meta
                for archive_meta in sorted_archives
                if not ignore_required
                and archive_meta.custom_internal
                and archive_meta.custom_internal.get(KEY_REQUIRED)
            ]
            if required_archives:
                new_archive_meta = required_archives[0]
                logger.debug("required update found: %s", new_archive_meta.version)
            else:
                new_archive_meta = sorted_archives[-1]
            new_archive_info = new_archives[new_archive_meta]
            self.new_archive_info = new_archive_info
            self.new_archive_local_path = pathlib.Path(
                self.target_dir, new_archive_meta.path.name
            )
            # patches must include all pre-releases and final releases up to,
            # and including, the latest archive as determined above
            new_patches = {
                target_meta: target_file
                for target_meta, target_file in all_new_targets.items()
                if target_meta.is_patch
                and _is_up_to(target_meta.version, new_archive_meta.version)
            }
            # determine size of patch update and archive update
            total_patch_size = sum(
                target_file.length for target_file in new_patches.values()
            )
            # abort patch update if any of the new patches have failed on a previous run
            abort_patch = False
            for patch_info in new_patches.values():
                patch_info_mod = deepcopy(patch_info)  # modify a copy, just to be sure
                patch_info_mod.path += SUFFIX_FAILED
                if self.find_cached_target(targetinfo=patch_info_mod):
                    logger.debug("aborting patch due to %s", patch_info_mod.path)
                    abort_patch = True
            # use file size to decide if we want to do a patch update or a
            # full update (if there are no patches, or if the current archive
            # is not available, we must do a full update)
            self.new_targets = new_patches
            no_patches = total_patch_size == 0
            patch_too_big = total_patch_size / new_archive_info.length > MAX_SIZE_RATIO
            no_archive = not self.current_archive_local_path.exists()
            if not patch or no_patches or patch_too_big or no_archive or abort_patch:
                # fall back on full update
                self.new_targets = {new_archive_meta: new_archive_info}
                logger.debug("full update available")
            else:
                # continue with patch update
                logger.debug("patch update(s) available")
        else:
            self.new_targets = {}
            logger.debug("no new archives found")
        self._cleanup_superseded_archives()
        return new_archive_meta

    # ------------------------------------------------
    # PRIVATE METHODS
    # ------------------------------------------------

    def _cleanup_superseded_archives(self) -> None:
        """Remove only verified, older archives after a successful refresh.

        Installer handoff never cleans the cache: the application must first
        restart and report its installed version. Unknown files, failed markers,
        patch targets and extraction directories are intentionally retained.
        """
        targets = self._trusted_targets()
        current = self.current_archive.version
        if targets is None or current is None:
            return
        protected = {self.current_archive_local_path.absolute()}
        if self.new_archive_local_path is not None:
            protected.add(self.new_archive_local_path.absolute())
        protected.update(
            path.absolute() for path in self.downloaded_target_files.values()
        )
        cache = pathlib.Path(self.target_dir)
        for name, info in targets.targets.items():
            target = TargetMeta(target_path=name)
            if not target.is_archive or target.name != self.current_archive.name:
                continue
            version = target.version
            if version is None or version >= current:
                continue
            # Match python-tuf's public cache filename convention, without
            # allowing metadata paths to address anything outside this folder.
            path = cache / parse.quote(info.path, "")
            try:
                if (
                    path.is_symlink()
                    or not path.is_file()
                    or path.absolute() in protected
                ):
                    continue
                before = path.stat()
                if self.find_cached_target(info, filepath=str(path)) is None:
                    continue
                after = path.stat(follow_symlinks=False)
                if (
                    before.st_dev,
                    before.st_ino,
                    before.st_size,
                    before.st_mtime_ns,
                ) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
                    continue
                path.unlink()
                logger.debug("Removed superseded cached archive: %s", path)
            except OSError as error:
                logger.warning("Could not clean cached archive %s: %s", path, error)

    def _trusted_targets(self) -> Targets | None:
        """
        Return the trusted top-level targets metadata, or None if not loaded.

        python-tuf has no public API to list all targets, so this reads the
        private Updater._trusted_set. Keep every access to it here: the client
        tests check that it still behaves as expected.
        """
        if Targets.type not in self._trusted_set:
            return None
        return self._trusted_set.targets

    def _download_updates(self, progress_hook: Callable[..., None] | None) -> bool:
        # download the new targets selected in check_for_updates
        self.downloaded_target_files = {}
        new_targets = self.new_targets or {}
        for target_meta, target_file in new_targets.items():
            # check if the target file has already been downloaded
            local_path_str = self.find_cached_target(targetinfo=target_file)
            if not local_path_str:
                # attach progress hook
                if progress_hook:
                    self._fetcher.attach_progress_hook(
                        hook=progress_hook, bytes_expected=target_file.length
                    )
                # download the target file
                local_path_str = self.download_target(targetinfo=target_file)
            self.downloaded_target_files[target_meta] = pathlib.Path(local_path_str)
        return len(self.downloaded_target_files) == len(new_targets)

    def _prepare_new_archive(self) -> pathlib.Path:
        """
        Check the downloaded full archive, or reconstruct it from the downloaded
        patches, and return its path.
        """
        new_archive_local_path = self.new_archive_local_path
        if new_archive_local_path is None:
            raise ValueError("no new archive selected: call check_for_updates")
        # either patch the current archive (if we have patches) or use new full archive
        if next(iter(self.downloaded_target_files.keys())).is_archive:
            # full archive is available
            if len(self.downloaded_target_files) != 1:
                raise ValueError("there should be only one downloaded *archive*")
            if not new_archive_local_path.exists():
                raise FileNotFoundError("the new archive file does not exist")
        else:
            # reconstruct full archive from patch(es)
            if not all(target.is_patch for target in self.downloaded_target_files):
                raise ValueError("all downloaded targets must be patches")
            Patcher.patch_and_verify(
                src_path=self.current_archive_local_path,
                dst_path=new_archive_local_path,
                patch_targets=self.downloaded_target_files,
            )
        return new_archive_local_path

    def _apply_updates(
        self,
        install: Installer,
        skip_confirmation: bool,
        confirm: Callable[[str], bool] | None = None,
        **kwargs: Any,
    ) -> bool:
        """
        kwargs are passed on to the 'install' callable

        Each attempt uses a fresh directory, kept available for asynchronous
        installers. A supplied extract_dir is used as its parent directory.
        """
        try:
            new_archive_local_path = self._prepare_new_archive()
        except Exception as e:
            # rename all failed targets in order to skip them (patches) or retry
            # them (archive) on the next run
            for _target, file_path in self.downloaded_target_files.items():
                renamed_path = file_path.replace(
                    file_path.with_suffix(file_path.suffix + SUFFIX_FAILED)
                )
                logger.debug("update failed: target renamed to %s", renamed_path)
            raise UpdateError(f"Update preparation failed: {e}") from e
        # extract archive to temporary directory
        if self._extract_dir_parent is not None:
            self._extract_dir_parent.mkdir(parents=True, exist_ok=True)
        # Do not use TemporaryDirectory: the Windows installer runs after exit.
        self.extract_dir = pathlib.Path(
            tempfile.mkdtemp(prefix="eztuf-", dir=self._extract_dir_parent)
        )
        # extract
        if zipfile.is_zipfile(new_archive_local_path):
            with zipfile.ZipFile(new_archive_local_path) as archive:
                for member in archive.infolist():
                    name = member.filename.replace("\\", "/")
                    destination = (self.extract_dir / name).resolve()
                    if (
                        pathlib.PureWindowsPath(name).anchor
                        or not destination.is_relative_to(self.extract_dir.resolve())
                        or member.external_attr >> 16 & 0o170000 == 0o120000
                    ):
                        raise ValueError(f"Unsafe zip member: {member.filename}")
                archive.extractall(self.extract_dir)
        else:
            shutil.unpack_archive(
                filename=new_archive_local_path,
                extract_dir=self.extract_dir,
                filter="data",
            )
        logger.debug("files extracted to %s", self.extract_dir)
        # install
        confirmation_message = f"Install update in {self.app_install_dir}? [y]/n"
        if skip_confirmation or (confirm is not None and confirm(confirmation_message)):
            # start a script that moves the extracted files to the app install
            # directory (overwrites existing files), then exit current process
            result = install(
                src_dir=self.extract_dir,
                dst_dir=self.app_install_dir,
                **kwargs,
            )
            return result is not False
        else:
            logger.warning("Installation aborted.")
            return False


class AuthUrllib3Fetcher(Urllib3Fetcher):
    """
    python-tuf urllib3 fetcher that adds authentication per server.

    `Client` creates one from its `session_auth` argument.
    """

    # ///////////////////////////////////////////////////////////////
    # INIT
    # ///////////////////////////////////////////////////////////////

    def __init__(
        self,
        session_auth: dict[str, tuple[str, str] | Mapping[str, str] | None]
        | None = None,
        **kwargs: Any,
    ) -> None:
        """
        This extends the default tuf Urllib3Fetcher, so we can specify
        authentication for each server.

        session_auth (optional):

            dict of the form {<scheme and server>: (<username>, <password>), ...}
            or {<scheme and server>: {<header name>: <header value>, ...}, ...}
            or some combination of those

        where <scheme and server> can be e.g. https://example.com
        or http://localhost:8000.

        A (username, password) tuple is sent as HTTP basic authentication. A
        mapping is sent as request headers, e.g.
        {"Authorization": "Bearer <token>"}. For credentials that change
        between requests, subclass and override `auth_headers`.

        Unlike tufup, requests.auth.AuthBase objects are not supported,
        because the fetcher is built on urllib3 instead of requests.

        Naming follows [RFC 2396][1], which defines a generic uri as:

            <scheme>://<authority><path>?<query>

        where <authority> can be <server>.

        kwargs are passed on to Urllib3Fetcher (socket_timeout, chunk_size,
        app_user_agent).

        [1]: https://datatracker.ietf.org/doc/html/rfc2396#section-3
        """
        super().__init__(**kwargs)
        self.session_auth = session_auth or {}
        for origin, auth in self.session_auth.items():
            url = parse.urlparse(origin)
            if (
                isinstance(auth, tuple)
                and url.scheme != "https"
                and url.hostname not in {"localhost", "127.0.0.1", "::1"}
            ):
                logger.warning(
                    "Basic authentication for %s uses an unencrypted transport",
                    url.hostname,
                )
        self._progress: Callable[..., Any] = _no_progress
        # Urllib3Fetcher._fetch sends its requests through the private
        # _proxy_env; wrapping it adds the headers while keeping upstream's
        # error handling.
        self._proxy_env = _HeaderInjector(
            proxy_env=self._proxy_env, get_headers=self.auth_headers
        )

    # ///////////////////////////////////////////////////////////////
    # PUBLIC METHODS
    # ///////////////////////////////////////////////////////////////

    def auth_headers(self, url: str) -> dict[str, str]:
        """Return the authentication headers to send with a request to url."""
        parsed_url = parse.urlparse(url)
        key = parse.urlunparse(
            parse.ParseResult._make(
                [parsed_url.scheme, parsed_url.netloc, "", "", "", ""]
            )
        )
        auth = self.session_auth.get(key)
        if auth is None:
            return {}
        if isinstance(auth, tuple):
            username, password = auth
            basic_auth = urllib3.make_headers(basic_auth=f"{username}:{password}")
            return {"Authorization": basic_auth["authorization"]}
        return dict(auth)

    def attach_progress_hook(
        self, hook: Callable[..., None], bytes_expected: int
    ) -> None:
        """
        Allow clients to attach a progress hook which gets called after every
        downloaded chunk.

        The hook must accept two kwargs: bytes_downloaded and bytes_expected
        """

        # sizes of the chunks downloaded since the hook was attached
        chunk_sizes: list[int] = []

        def progress(bytes_new: int) -> None:
            chunk_sizes.append(bytes_new)
            return hook(
                bytes_downloaded=sum(chunk_sizes), bytes_expected=bytes_expected
            )

        self._progress = progress

    # ------------------------------------------------
    # PRIVATE METHODS
    # ------------------------------------------------

    def _chunks(self, response: urllib3.BaseHTTPResponse) -> Iterator[bytes]:
        """Call progress hook for every chunk."""
        for data in super()._chunks(response=response):
            self._progress(bytes_new=len(data))
            yield data


class _HeaderInjector:
    """Add per-request headers to the requests of a tuf ProxyEnvironment."""

    # ///////////////////////////////////////////////////////////////
    # INIT
    # ///////////////////////////////////////////////////////////////

    def __init__(
        self, proxy_env: Any, get_headers: Callable[[str], Mapping[str, str]]
    ) -> None:
        self._proxy_env = proxy_env
        self._get_headers = get_headers

    # ///////////////////////////////////////////////////////////////
    # PUBLIC METHODS
    # ///////////////////////////////////////////////////////////////

    def request(
        self, method: str, url: str, **request_kw: Any
    ) -> urllib3.BaseHTTPResponse:
        extra_headers = self._get_headers(url)
        if not extra_headers:
            return self._proxy_env.request(method, url, **request_kw)
        # headers passed to a request replace the pool manager's defaults
        # (User-Agent), so merge them
        parsed_url = parse_url(url)
        manager = self._proxy_env.get_pool_manager(parsed_url.scheme, parsed_url.host)
        headers = {**manager.headers, **extra_headers}
        return manager.request(method, url, headers=headers, **request_kw)


# ///////////////////////////////////////////////////////////////
# PRIVATE HELPERS
# ///////////////////////////////////////////////////////////////


def _is_allowed_release(version: Version | None, prereleases: str) -> bool:
    """Final releases are always allowed, pre-releases down to the given levels."""
    if version is None:
        return False
    return not version.pre or version.pre[0] in prereleases


def _is_up_to(version: Version | None, latest: Version | None) -> bool:
    """True if version <= latest (both versions are known to be valid here)."""
    if version is None or latest is None:
        raise TypeError("invalid version")
    return version <= latest


def _no_progress(bytes_new: int) -> None:
    """Default progress hook: does nothing."""


# ///////////////////////////////////////////////////////////////
# PUBLIC API
# ///////////////////////////////////////////////////////////////

__all__ = [
    "MAX_SIZE_RATIO",
    "SUFFIX_FAILED",
    "AuthUrllib3Fetcher",
    "Client",
    "RepositoryError",
    "UpdateError",
]
