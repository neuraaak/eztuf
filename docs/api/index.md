# API reference

Curated index of the public `eztuf` API. Modules prefixed with `_` are
internal and not part of the API.

## Compatibility policy

Starting with 1.0, documented public Python imports, signatures and behavior
are stable within the 1.x series. Patch releases correct defects; minor releases
add compatible functionality. Incompatible public API changes require a new
major version. Deprecated compatibility aliases remain available in 1.x, with
their existing warnings. The optional Rust installer is stable on Windows and
Linux and is accessed through the documented Python API. Private implementation
details, including the internal Rust IPC protocol, are outside this Python API
compatibility commitment.

Version 1.0 retains the 0.5 public API and fixes GUI cancellation reporting.
Installer callbacks may return `False` to cancel; existing callbacks returning
`None` still report a successful handoff. For changes
from earlier releases, see the [0.5 migration guide](../guides/migrating-to-0.5.md).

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
