# API reference

Curated index of the public `eztuf` API. Modules prefixed with `_` are
internal and not part of the API.

## 📦 Modules

| Component                             | Description                                                    | Page                                       |
| :------------------------------------ | :------------------------------------------------------------- | :----------------------------------------- |
| `Client`, `AuthUrllib3Fetcher`        | Update client and its authenticated fetcher (`eztuf.client`)   | [Client](reference/client.md)              |
| `Repository`                          | Repository facade: configuration, bundles, keys (`eztuf.repo`) | [Repository](reference/repository.md)      |
| `Keys`, `Roles`, key helpers          | Key files and role metadata (`eztuf.repo`)                     | [Keys and roles](reference/keys-roles.md)  |
| `TargetMeta`, `Patcher`               | Target file names, versions and patches (`eztuf.common`)       | [Targets and patches](reference/common.md) |
| `migrate_keys` and legacy key helpers | Conversion of tufup key files (`eztuf.repo.migrate`)           | [Key migration](reference/migrate.md)      |
| `get_updater_path` | Select a bundled updater binary for the host or an explicit application target (`eztuf.updater`) | [Updater binaries](reference/updater.md) |

The `eztuf` command line is described in the [CLI reference](../cli/index.md).

## 🔍 Full reference

For the complete auto-generated API dump from docstrings, open the
[full reference index](reference/index.md).
