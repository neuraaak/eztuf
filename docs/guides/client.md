# Client usage

Add eztuf to an application so it updates itself. The
[client example](../examples/index.md) is a complete, runnable app.

## 🔧 Prerequisites

- a repository served over HTTP(S) (see [Repository workflow](repository.md))
- the repository's first root metadata file (`1.root.json`), shipped with the
  application

## 📝 Steps

### 1. Ship the trusted root metadata

The root metadata lists the keys the client trusts. Include `1.root.json` in
the application bundle (with PyInstaller, in the `.spec` file) and pass its
content as `bootstrap`. Newer root versions are downloaded and verified
against it.

### 2. Create the client and update

```python
import pathlib

from eztuf.client import Client

APP_DIR = pathlib.Path(...)  # e.g. %LOCALAPPDATA%\MyApp
client = Client(
    app_name="my_app",
    app_install_dir=pathlib.Path(...),  # where the app is installed
    current_version="1.0",
    metadata_dir=APP_DIR / "metadata",
    metadata_base_url="https://example.com/metadata/",
    target_dir=APP_DIR / "targets",
    target_base_url="https://example.com/targets/",
    bootstrap=(BUNDLE_DIR / "1.root.json").read_bytes(),
)
if client.check_for_updates():
    client.download_and_apply_update()
```

The application must create `metadata_dir` and `target_dir` first.
`check_for_updates(pre="rc")` also accepts release candidates, see
[Versions and release channels](../concepts/index.md#versions-and-release-channels).

!!! note "Without `bootstrap`"
    As in tufup, `bootstrap` can be left out: the client then reads
    `root.json` from `metadata_dir`, which the application must copy there
    before the first update. Passing `bootstrap` is safer, because a file in
    `metadata_dir` can be changed by anything that can write there.

### 3. Choose how updates are installed

`download_and_apply_update()` extracts the new archive to a temporary
directory, asks for confirmation (`skip_confirmation=True` skips it) and calls
the installer:

- **Windows**: a batch script moves the files with robocopy in a new console,
  and the app exits. Options: `as_admin=True` (UAC prompt),
  `log_file_name`, `process_creation_flags`, `batch_template`,
  `robocopy_options_override`.
- **macOS**: the files are copied, the app restarts and exits.
- **Other platforms**: pass your own `install(src_dir, dst_dir, **kwargs)`
  callable.

`purge_dst_dir=True` deletes **everything** in the install directory before
the new files are moved in, except the paths listed in `exclude_from_purge`.

!!! danger
    Only use `purge_dst_dir=True` if the app is installed in its own
    directory. Run from the Desktop or Downloads folder, it would delete
    unrelated files.

### 4. Authenticate to the server (optional)

`session_auth` maps each server to its credentials:

```python
session_auth = {
    "https://example.com": ("username", "password"),  # HTTP basic auth
    "https://cdn.example.com": {"Authorization": "Bearer <token>"},  # headers
}
client = Client(..., session_auth=session_auth)
```

For credentials that change between requests, subclass
[`AuthUrllib3Fetcher`](../api/reference/client.md) and override
`auth_headers`.

## ✅ Result

The application checks the repository, downloads verified updates (patches
when possible) and installs them.

## Handling failures

`check_for_updates()` raises `eztuf.RepositoryError` if metadata refresh fails
with `refresh_required=True`. With the default `False`, it returns `None`.
The original python-tuf exception is retained as `__cause__`.

`download_and_apply_update()` raises `eztuf.UpdateError` for download,
preparation, extraction or installation failures. It returns `False` when
there is no update, confirmation is declined, the native window is closed
before confirmation, or a custom installer returns `False`. A custom installer
returning `None` or `True` reports a successful handoff for compatibility.
The default installer can still exit the application as documented above. Catch `eztuf.EztufError` to handle either
failure; these classes are also available from `eztuf.exceptions`.

Callers must propagate the returned boolean instead of reporting success merely
because the call returned normally. On GUI acceptance, `SystemExit(0)` requests
application shutdown; Rust waits for the parent process to terminate before
installing. Cancellation returns `False` and must leave the application running.

## Confirmation without stdin (0.5)

Library calls never prompt. Pass `confirm=callback` to
`download_and_apply_update()`; the callback receives the question and returns a
boolean. Without a callback, an unconfirmed legacy installation returns `False`.
Use `skip_confirmation=True` only when the application has already obtained
approval. The native GUI keeps its own confirmation window; a legacy fallback
uses the callback too. A terminal application can opt in explicitly:

```python
client.download_and_apply_update(confirm=lambda prompt: input(prompt) in {"", "y"})
```

## Restart after a native GUI update

With `gui=True`, a successful update restarts the application with its original
command and launch arguments by default. The working directory at handoff is
preserved. Set `restart_command=[executable, *arguments]` to replace the complete
command, or `restart_command=[]` to disable relaunch. See
[native GUI installation](../api/reference/updater.md#install-with-the-native-gui)
for examples and Python script/module invocation handling.

## Conservative archive cache retention

After `check_for_updates()` successfully refreshes trusted metadata, eztuf may
remove cached archives **strictly older than the application's reported current
version**. A candidate must belong to this application, appear in the trusted
top-level targets metadata, and still match its signed length and hashes.
The cache filename follows python-tuf's URL-encoded target-path convention.

No cleanup runs during installer handoff. Returning from a custom installer,
cancelling a confirmation or starting an asynchronous installer does not advance
the client's current version. A restarted application must report the version
actually installed; until then the current patch base and downloaded future
archives remain available for retry. A failed metadata refresh does not clean
anything. A fresh client instance is used for each update check, as required by
the underlying python-tuf updater lifecycle.

Cleanup retains the current archive, selected/downloaded inputs, all patches,
`.failed` markers, unknown or modified files, symlinks, other applications'
files and every extraction/staging directory. Older files no longer listed in
trusted metadata are retained rather than guessed from their names. Deletion
errors are logged and do not block checking for an update. Use a separate target
cache per application installation/version; a cache shared by distinct installed
versions cannot identify which patch bases the other installation still needs.
