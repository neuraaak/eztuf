---
hide:
  - navigation
  - toc
---

<div class="ez-hero" markdown>

![](assets/branding/logo.svg){ .ez-hero__logo width="128" }

# Eztuf

Ship updates your users can trust: signed releases, small patches, every byte checked.
{ .ez-hero__tagline }

[Get started](getting-started.md){ .md-button .md-button--primary }
[Build an example](examples/index.md#build-your-own-example){ .md-button }

<div class="ez-hero__flow" markdown>

1. [`root`](key-files.md)
2. [`timestamp`](concepts/index.md#application-updates-and-tuf)
3. [`snapshot`](concepts/index.md#application-updates-and-tuf)
4. [`targets`](concepts/index.md#application-updates-and-tuf)
5. [Verified patch](concepts/index.md#archives-and-patches)

</div>

</div>

--8<-- "includes/release-demo.md"

Recorded from a real run of the `eztuf` command. Only the folder path is shortened.
{ .ez-demo__caption }

**eztuf** is a library for automated application updates built on
[python-tuf](https://github.com/theupdateframework/python-tuf), the reference
implementation of [The Update Framework (TUF)](https://theupdateframework.io/).

[![PyPI version](https://img.shields.io/pypi/v/eztuf?style=flat&logo=pypi&logoColor=white&cacheSeconds=900)](https://pypi.org/project/eztuf/)
[![Python versions](https://img.shields.io/pypi/pyversions/eztuf?style=flat&logo=python&logoColor=white&cacheSeconds=900)](https://pypi.org/project/eztuf/)
[![PyPI status](https://img.shields.io/pypi/status/eztuf?style=flat&logo=pypi&logoColor=white&cacheSeconds=900)](https://pypi.org/project/eztuf/)
[![License](https://img.shields.io/badge/license-MIT-green?style=flat&logo=github&logoColor=white&cacheSeconds=900)](https://github.com/neuraaak/eztuf/blob/main/LICENSE)
[![CI](https://img.shields.io/github/actions/workflow/status/neuraaak/eztuf/02-tag-sync.yml?branch=main&style=flat&label=ci&logo=githubactions&logoColor=white&cacheSeconds=900)](https://github.com/neuraaak/eztuf/actions/workflows/02-tag-sync.yml?query=branch%3Amain)
[![Docs](https://img.shields.io/badge/docs-GitHub%20Pages-blue?style=flat&logo=materialformkdocs&logoColor=white&cacheSeconds=900)](https://neuraaak.github.io/eztuf/)
[![uv](https://img.shields.io/badge/package%20manager-uv-DE5FE9?style=flat&logo=uv&logoColor=white&cacheSeconds=900)](https://github.com/astral-sh/uv)
[![linter](https://img.shields.io/badge/linter-ruff-D7FF64?style=flat&logo=ruff&logoColor=white&cacheSeconds=900)](https://github.com/astral-sh/ruff)
[![type checker](https://img.shields.io/badge/type%20checker-ty-261230?style=flat&logo=astral&logoColor=white&cacheSeconds=900)](https://github.com/astral-sh/ty)
[![tests](https://img.shields.io/badge/tests-pytest-0A9EDC?style=flat&logo=pytest&logoColor=white&cacheSeconds=900)](https://github.com/pytest-dev/pytest)

!!! info "Status: stable"
    Version 1.0 establishes the [documented Python API](api/index.md) as stable
    for the 1.x series. Python 3.13+ is tested on Windows, Linux and macOS.
    The optional Rust installer is stable on Windows and Linux; it has no macOS
    binary.
    When upgrading from earlier releases, review the
    [0.5 migration guide](guides/migrating-to-0.5.md). Version 1.0
    retains the 0.5 public API and corrects reporting of GUI cancellation.

## 🚀 Quick start

=== "uv"

    ```bash
    uv add eztuf
    ```

=== "pip"

    ```bash
    pip install eztuf
    ```

```python
from pathlib import Path

from eztuf.client import Client

APP_DIR = Path.home() / ".my_app"  # (1)!

client = Client(
    app_name="my_app",
    app_install_dir=Path(__file__).parent,
    current_version="1.0.0",
    metadata_dir=APP_DIR / "metadata",
    metadata_base_url="https://example.com/metadata/",
    target_dir=APP_DIR / "targets",
    target_base_url="https://example.com/targets/",
    bootstrap=Path("1.root.json").read_bytes(),  # (2)!
)
if client.check_for_updates():
    client.download_and_apply_update()
```

1. The application creates the `metadata` and `targets` folders first.
2. The first root metadata file, shipped with the application: it lists the keys the client trusts.

The releases come from a repository you create and sign with the `eztuf` command:
see the [repository workflow](guides/repository.md).

## ✨ Key features

- Signed releases, checked by python-tuf before anything is installed.
- Patches between versions, so that clients download less than a full archive.
- Release channels: clients can opt in to alpha, beta or release candidate versions.
- One `eztuf` command to create the repository, publish releases and renew signatures.
- Reads repositories created with tufup, with a one-time conversion of the key files.

## 📚 Documentation

<div class="grid cards" markdown>

- :material-rocket-launch: **[Getting started](getting-started.md)**

    ---

    Install eztuf and find your way in the docs.

- :material-shield-key: **[Concepts](concepts/index.md)**

    ---

    How updates, archives, patches and channels work.

- :material-source-fork: **[Origin and credits](origin.md)**

    ---

    Where eztuf comes from and why the fork exists.

- :material-map-marker-path: **[Roadmap](roadmap.md)**

    ---

    What the port delivered and what comes next.

- :material-source-repository: **[Repository workflow](guides/repository.md)**

    ---

    Create a repository and publish releases.

- :material-cellphone-arrow-down: **[Client usage](guides/client.md)**

    ---

    Make an application update itself.

- :material-key-variant: **[Key files](key-files.md)**

    ---

    Format and location of the signing key files.

- :material-hammer-wrench: **[Development](development.md)**

    ---

    Set up a local environment and run the checks.

- :material-swap-horizontal: **[Migrating from tufup](guides/migrating-from-tufup.md)**

    ---

    What changes for tufup users.

- :material-api: **[API reference](api/index.md)**

    ---

    Public modules, generated from docstrings.

- :material-console: **[CLI reference](cli/index.md)**

    ---

    The `eztuf` command and its options.

- :material-code-braces: **[Examples](examples/index.md)**

    ---

    A code generator and two runnable scripts.

- :material-graph: **[Architecture](architecture.md)**

    ---

    Import graph of the package, generated from code.

- :material-shield-check: **[Coverage](coverage.md)**

    ---

    Test coverage report.

- :material-history: **[Changelog](changelog.md)**

    ---

    Release history, generated from commits.

</div>

## 📋 Requirements

- Python >= 3.13
- Windows or macOS; on other platforms, your own `install` callable
- `tuf >= 7.0, < 8`
- `bsdiff4 >= 1.2, < 2`

## ⚖️ License

MIT. See [LICENSE](https://github.com/neuraaak/eztuf/blob/main/LICENSE).
