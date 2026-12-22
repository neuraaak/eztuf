---
hide:
  - navigation
  - toc
---

<div class="ezt-hero" markdown>
<div class="ezt-hero__layout" markdown>
<div markdown>

# eztuf

Ship updates your users can trust.
{ .ezt-hero__tagline }

Signed releases, small patches and a client that checks every byte before it
installs. For Python applications, built on The Update Framework.
{ .ezt-hero__lead }

[Get started](getting-started.md){ .md-button .md-button--primary }
[Write my code](examples/index.md#build-your-own-example){ .md-button }

</div>
<div class="ezt-check">
<p class="ezt-check__title">How a client accepts my_app 1.1.0</p>
<ol>
<li style="--i:0"><strong>root.json</strong><span>Keys trusted since the first install</span></li>
<li style="--i:1"><strong>timestamp.json</strong><span>Signed recently, not a replay</span></li>
<li style="--i:2"><strong>snapshot.json</strong><span>Metadata from the same release</span></li>
<li style="--i:3"><strong>targets.json</strong><span>Expected size and hash of each file</span></li>
<li style="--i:4"><strong>my_app-1.1.0.patch</strong><span>Matches, so it can be installed</span></li>
</ol>
</div>
</div>
</div>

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

## 🎬 A release cycle

--8<-- "includes/release-demo.md"

Recorded from a real run of the `eztuf` command. Only the folder path is
shortened.
{ .ezt-caption }

!!! info "Status: stable"
    Version 1.0 establishes the [documented Python API](api/index.md) as stable
    for the 1.x series. Python 3.13+ is tested on Windows and Linux; macOS CI
    remains deferred. The optional Rust installer is stable on Windows and Linux.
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

## 📚 Documentation

<div class="grid cards" markdown>

- :material-rocket-launch: **[Getting started](getting-started.md)**

    ---

    Install eztuf and find your way in the docs.

- :material-shield-key: **[Concepts](concepts/index.md)**

    ---

    How updates, archives, patches and channels work.

- :material-source-repository: **[Repository workflow](guides/repository.md)**

    ---

    Create a repository and publish releases.

- :material-cellphone-arrow-down: **[Client usage](guides/client.md)**

    ---

    Make an application update itself.

- :material-code-braces: **[Examples](examples/index.md)**

    ---

    A code generator and two runnable scripts.

- :material-key-variant: **[Key files](key-files.md)**

    ---

    Format and location of the signing key files.

- :material-swap-horizontal: **[Migrating from tufup](guides/migrating-from-tufup.md)**

    ---

    What changes for tufup users.

- :material-api: **[API reference](api/index.md)**

    ---

    Public modules, generated from docstrings.

- :material-console: **[CLI reference](cli/index.md)**

    ---

    The `eztuf` command and its options.

- :material-source-fork: **[Origin and credits](origin.md)**

    ---

    Where eztuf comes from and why the fork exists.

- :material-map-marker-path: **[Roadmap](roadmap.md)**

    ---

    What the port delivered and what comes next.

- :material-hammer-wrench: **[Development](development.md)**

    ---

    Set up a local environment and run the checks.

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

## 📄 License

MIT. See [LICENSE](https://github.com/neuraaak/eztuf/blob/main/LICENSE).
