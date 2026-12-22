# Concepts

How eztuf updates an application, and what it relies on. This page is ported
from the [tufup](https://github.com/dennisvang/tufup) README.

## 🔐 Application updates and TUF

A basic update cycle for a self-updating application:

1. The development team creates a new release and puts it on a server.
2. An older version of the app, in the field, asks the server for updates.
3. The old app finds the new release, downloads it and installs it.

The cycle is simple until you consider
[the security risks](https://theupdateframework.io/security/): an app must
never install files that an attacker replaced or replayed.
[python-tuf](https://github.com/theupdateframework/python-tuf), the reference
implementation of [The Update Framework (TUF)](https://theupdateframework.io/),
handles that part. eztuf builds on it and adds the application-level tools.

Read the [TUF overview](https://theupdateframework.io/overview/) and its
[metadata](https://theupdateframework.io/metadata/) page before you set up a
repository. eztuf supports the four top-level TUF roles (`root`, `targets`,
`snapshot`, `timestamp`), without delegations.

## 🔄 Repository side and client side

On the **repository** side, the developer:

- changes the application code
- **creates a new archive of the application and a patch from the previous one**
- **signs the resulting metadata**
- uploads the files to a server

On the **client** side, the application:

- **checks for updates**
- **downloads the update files**
- **applies them (installation)**

Steps in bold are covered by eztuf: `eztuf.repo` and the `eztuf` command line
on the repository side, `eztuf.client` on the client side. Uploading is up to
you, because it depends on your server.

```mermaid
sequenceDiagram
    participant R as Repository tools
    participant S as Update server
    participant C as Application
    R->>R: Create archive and patch
    R->>R: Sign targets, snapshot, timestamp
    R->>S: Upload metadata and targets
    C->>S: Request timestamp, snapshot, targets
    S-->>C: Signed metadata
    C->>C: Check signatures, versions, expiry
    C->>S: Request patches, or the archive
    S-->>C: Target files
    C->>C: Check size and hash, then install
```

eztuf does not care how the application is bundled: a plain Python script, a
PyInstaller bundle or any other folder of files. It moves bundles from the
repository to the installation directory, securely.

## 📦 Archives and patches

Internally, eztuf works with **archives** (gzipped tar files of a bundle) and
**patches** (binary differences between two successive archives). Every
archive except the first one has a patch.

File names follow the pattern `<name>-<version><suffix>`:

- `name` holds only alphanumeric characters, underscores and hyphens
- `version` is a [PEP 440](https://peps.python.org/pep-0440/) version
- `suffix` is `.tar.gz` (archive) or `.patch` (patch)

!!! warning
    File names cannot contain whitespace, so neither can the application name.

Patches are usually much smaller than archives, so the client updates with
patches when it can. If the total size of the patches gets close to the size
of the full archive, it downloads the archive instead.

## 🏷️ Versions and release channels

The version given when a bundle is added to the repository must comply with
PEP 440 (eztuf parses it with `packaging.version.Version`). The client compares
versions to find updates.

By default the client only considers final releases. Pass `pre` to
[`Client.check_for_updates()`](../api/reference/client.md) to include
pre-releases down to a level: `"a"` (alpha), `"b"` (beta) or `"rc"` (release
candidate).

For example, the latest final release is `1.3.0`, the latest pre-release is
`2.0.0a3`, and an app in the field runs `1.0.0`. On the default, `"rc"` or
`"b"` channel the app finds `1.3.0`; on the `"a"` channel it finds `2.0.0a3`.
eztuf assumes a linear release history:

```text
0.0 < 0.1a < 0.1b < 0.1rc < 0.1rc1 < 0.1 < ...
```

A release can be marked as **required**: the client then installs it before
any newer release. Keep required releases rare.

## 💻 Platform support

The repository tools run on any platform. The client installs updates on
**Windows** (a batch script with robocopy, optionally as administrator) and
**macOS** (copy, then restart). On other platforms, pass your own `install`
callable to `Client.download_and_apply_update()`. Linux applications are
usually better served by native packaging, Flatpak or Snap.
