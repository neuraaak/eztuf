# Repository workflow

Create an update repository, publish releases and maintain the keys. The
[repository example](../examples/index.md) runs the whole workflow from
Python.

## 🔧 Prerequisites

- eztuf installed in the environment where you build releases
- a folder with the application bundle of each release

## 📝 Initialize the repository

Run `eztuf init` in the folder that will hold the repository configuration:

```bash
eztuf init
```

The command asks for the application name, the repository and key
directories, the key names of each role, which keys to encrypt, the
expiration delays and the signature thresholds. It saves the answers in
`.tufup-repo-config` in the current directory, creates the key pairs and
publishes the first root metadata.

To choose roles, keys and thresholds in a form and see the resulting file, use
the [example generator](../examples/index.md#build-your-own-example).

The same configuration can be created from Python:

```python
from eztuf.repo import Repository

repo = Repository(
    app_name="my_app",
    repo_dir="repository",
    keys_dir="keystore",
    encrypted_keys=["root", "targets"],
)
repo.save_config()
repo.initialize()
```

!!! warning "Keep private keys offline"
    `initialize()` creates the private keys in the key store. Move the keys of
    the offline roles (`root`, `targets`) to separate, safe storage. Signing
    commands look for private keys in the directories you pass them,
    recursively. See [Key files](../key-files.md).

## 🚀 Publish a release

Add the bundle of the new release, then sign with the keys of the roles that
changed:

```bash
eztuf targets add 2.0 path/to/bundle keystore path/to/offline/keys
```

This creates the archive `my_app-2.0.tar.gz`, a patch from the previous
archive, adds both to the `targets` metadata and signs `targets`, `snapshot`
and `timestamp`. Options: `--skip-patch`, `--required` and
`--meta '{"changes": [...]}'` for custom metadata.

In Python:

```python
repo = Repository.from_config()
repo.add_bundle(new_version="2.0", new_bundle_dir="path/to/bundle")
repo.publish_changes(private_key_dirs=["keystore", "path/to/offline/keys"])
```

Then upload the new files of `repository/targets` and `repository/metadata`
to the update server.

## ⏰ Refresh expiration dates

Metadata expires: `timestamp` and `snapshot` quickly, `root` slowly. Re-sign a
role before it expires; the roles that depend on it are refreshed too:

```bash
eztuf sign snapshot -e 7 keystore/online_secrets
```

## 🔑 Add or replace keys

Create a key pair and register it for a role:

```bash
eztuf keys new_root --create --encrypted add root path/to/keys
```

Replace a key, for example after a compromise. Changes to root are signed with
both the old and the new key:

```bash
eztuf keys root_three --create replace root_two path/to/keys
```

With several root keys, use `Repository.threshold_sign()` on each key
holder's system until the root threshold is met.

## ✅ Result

The repository holds signed metadata and the archives and patches of each
release, ready to serve over HTTP(S). See the
[CLI reference](../cli/index.md) for every command and option.

## Explicit interaction (0.5)

The library does not read stdin. `Keys` and `Roles` accept `create_dirs=True`
when their directories should be created. `Repository.initialize()` still
creates its repository directories explicitly. Existing key pairs are retained
by `Keys.create()`; `Keys.create_key_pair(..., overwrite=True)` explicitly permits
replacement. An existing archive is reused unless `overwrite=True` is passed to
`make_gztar_archive()` or `Repository.add_bundle()`.

For encrypted keys, pass `password=` to `Keys.create_key_pair()`, `load_signer()`
or `Roles.sign_role()`. Repository initialization/signing/publishing and
`Keys.create()` accept `password_provider(path)`; it returns a password or
`None` for an unencrypted key. `migrate_keys()` also requires this callback
when converting encrypted legacy files. Passwords and callbacks are never saved
in repository configuration. The CLI continues to ask its interactive questions.
