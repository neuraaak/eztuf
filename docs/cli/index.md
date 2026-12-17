# CLI reference

The `eztuf` command manages an update repository. It reads and writes the
repository configuration (`.tufup-repo-config`) in the current directory, so
run it from the folder where `eztuf init` was run. `python -m eztuf` works
too.

```text
eztuf [-h] [-v] {docs,init,targets,keys,sign,migrate-keys} ...
```

| Option            | Description                  |
| :---------------- | :--------------------------- |
| `-v`, `--version` | Show version and exit.       |
| `-d`, `--debug`   | Debug logging (per command). |

Every command that signs takes `key_dirs`: one or more directories searched
recursively for private keys.

## docs

`eztuf docs` opens `https://neuraaak.github.io/eztuf/<version>/`, using the
installed package version. If no browser is available, it prints the same URL.
The matching docs must already be published; there is no fallback to `latest`
or `unreleased`. This command does not require repository configuration.

## ⚙️ init

```text
eztuf init [-d]
```

Create or modify the repository configuration interactively, save it, create
the missing key pairs and publish the first root metadata. Safe to run on an
existing repository.

## 📦 targets

```text
eztuf targets add [-s] [-r] [-m META] app_version bundle_dir key_dirs [key_dirs ...]
eztuf targets remove-latest key_dirs [key_dirs ...]
```

| Argument             | Description                                  |
| :------------------- | :------------------------------------------- |
| `app_version`        | Application version (PEP 440).               |
| `bundle_dir`         | Directory containing the application bundle. |
| `-s`, `--skip-patch` | Skip patch creation.                         |
| `-r`, `--required`   | Mark the release as required.                |
| `-m`, `--meta`       | Custom metadata, as a JSON object.           |

`add` creates the archive and the patch of the bundle, registers them and
publishes the changes. `remove-latest` removes the latest bundle and publishes
the changes.

## 🔑 keys

```text
eztuf keys [-c] [-e] new_key_name
eztuf keys [-c] [-e] new_key_name add {root,targets,snapshot,timestamp} key_dirs [key_dirs ...]
eztuf keys [-c] [-e] new_key_name replace old_key_name key_dirs [key_dirs ...]
```

| Argument            | Description                                               |
| :------------------ | :-------------------------------------------------------- |
| `new_key_name`      | Name of the new private key (the public key gets `.pub`). |
| `-c`, `--create`    | Create the new key pair.                                  |
| `-e`, `--encrypted` | The new private key is (to be) encrypted.                 |
| `add <role>`        | Register the new public key for this role.                |
| `replace <old>`     | Revoke the old key and replace it with the new one.       |

## ✍️ sign

```text
eztuf sign [-e [EXPIRATION_DAYS]] {root,targets,snapshot,timestamp} key_dirs [key_dirs ...]
```

Sign a role. With `-e`, set its expiration date to that many days from today
(the configured default if no number is given); the version and expiration
date of the dependent roles are updated too.
Without `-e`, add a signature only (threshold signing).

## 🔁 migrate-keys

```text
eztuf migrate-keys source_dir target_dir
```

Convert key files created by tufup to the eztuf format, keeping their key IDs.
The original files are left untouched. See
[Key files](../key-files.md#key-files-created-by-tufup).
