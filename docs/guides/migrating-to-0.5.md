# Migrating to eztuf 0.5

Version 0.5 keeps the documented imports for `Client`, `Repository`, `Keys`,
`Roles` and key/archive helpers. Repository implementation files are private;
continue importing from `eztuf.repo`. Importing the client no longer loads the
repository or CLI, and `eztuf.main()` remains a compatible lazy entry point.

## Explicit interaction

Library calls no longer use `input()` or `getpass()`. Terminal users can keep
using the existing CLI commands and prompts. Embedding applications supply
values or callbacks explicitly:

```python
from eztuf.repo import Keys, load_signer

public_path = Keys.create_key_pair(private_path, encrypted=True, password=password)
signer = load_signer(private_path, password=password)
```

`Keys.create_key_pair()` raises `FileExistsError` for an existing pair unless
`overwrite=True` is given. `Keys.create()` retains existing complete pairs.
`Keys` and `Roles` only create missing directories with `create_dirs=True`;
`Repository.initialize()` still creates its own directories. Existing archives
are reused unless `overwrite=True` is given to `make_gztar_archive()` or
`Repository.add_bundle()`.

For initialization, signing and publication, pass `password_provider(path)` to
`Repository.initialize()`, `threshold_sign()` or `publish_changes()`. `Keys.create()`
also accepts this callback. It returns a password string, or `None` for an
unencrypted key. Encrypted legacy migration through `migrate_keys()` requires
the callback too. Callbacks and passwords are never saved in configuration.

For legacy client installation, pass `confirm=callback` to
`download_and_apply_update()`. It receives a question and returns a boolean;
without a callback, an unconfirmed installation returns `False`.
`skip_confirmation=True` explicitly bypasses confirmation. The native GUI keeps
its own confirmation, while its legacy fallback uses the same callback.

```python
client.download_and_apply_update(confirm=lambda prompt: input(prompt) in {"", "y"})
```

## Validation and errors

Invalid repository JSON, non-object configurations, unknown settings and wrong
value types now raise `ValueError` rather than silently returning an empty
configuration. Only a missing configuration file returns `{}` from
`Repository.load_config()`; `from_config()` requires `app_name`. Supplied
`key_map`, `expiration_days` and `thresholds` must include all four top-level
roles, with nonempty key lists and positive integer days/thresholds. Omit an
entire mapping to use its defaults. Configuration files are read as UTF-8. Path settings must be nonempty strings;
the Python constructor also accepts `Path` objects.

`TargetMeta(name=..., version=...)` requires a valid application name and a
PEP 440 version without whitespace. Use `target_path=...` when inspecting remote
target names; that parsing remains lenient. Basic authentication for remote
plain HTTP origins logs a warning without exposing credentials. Localhost is
exempt; configure HTTPS for remote credentials.

The 0.4.1 `EztufError`, `RepositoryError` and `UpdateError` hierarchy remains.
`GuiStartupError` is now explicitly exported from `eztuf.updater`.

## Types and deprecations

`eztuf.types` exports `Installer` (a callback protocol), `Theme`
(`"light"`, `"dark"`, `"system"`), `PasswordProvider` and `RolesDict[T]`
(a typed setting for root, targets, snapshot and timestamp).

The old `eztuf.repo.Base`, `eztuf.repo.TOP_LEVEL_ROLE_NAMES` and
`eztuf.client.DEFAULT_EXTRACT_DIR` lookups remain temporarily available with
`DeprecationWarning`. Use `Keys`/`Roles`, import role names from
`tuf.api.metadata`, and pass an explicit extraction parent through `extract_dir`
instead. The old constant never controlled the current per-attempt extraction
directory. Version 0.5.1 adds conservative
[archive cache retention](client.md#conservative-archive-cache-retention).
These compatibility aliases and their warnings remain in 1.x.
