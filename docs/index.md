# Eztuf

[![PyPI version](https://img.shields.io/pypi/v/eztuf?style=flat&logo=pypi&logoColor=white&cacheSeconds=900)](https://pypi.org/project/eztuf/)
[![Python versions](https://img.shields.io/pypi/pyversions/eztuf?style=flat&logo=python&logoColor=white&cacheSeconds=900)](https://pypi.org/project/eztuf/)
[![PyPI status](https://img.shields.io/pypi/status/eztuf?style=flat&logo=pypi&logoColor=white&cacheSeconds=900)](https://pypi.org/project/eztuf/)
[![License](https://img.shields.io/badge/license-MIT-green?style=flat&logo=github&logoColor=white&cacheSeconds=900)](https://github.com/neuraaak/eztuf/blob/main/LICENSE)
[![CI](https://img.shields.io/github/actions/workflow/status/neuraaak/eztuf/02-tag-sync.yml?branch=main&style=flat&label=ci&logo=githubactions&logoColor=white&cacheSeconds=900)](https://github.com/neuraaak/eztuf/actions/workflows/02-tag-sync.yml?query=branch%3Amain)
[![Docs](https://img.shields.io/badge/docs-GitHub%20Pages-blue?style=flat&logo=materialformkdocs&logoColor=white&cacheSeconds=900)](https://neuraaak.github.io/eztuf/)
[![uv](https://img.shields.io/badge/package%20manager-uv-DE5FE9?style=flat&logo=uv&logoColor=white&cacheSeconds=900)](https://github.com/astral-sh/uv)
[![linter](https://img.shields.io/badge/linter-ruff-D7FF64?style=flat&logo=ruff&logoColor=white&cacheSeconds=900)](https://github.com/astral-sh/ruff)
[![type checker](https://img.shields.io/badge/type%20checker-ty-261230?style=flat&logo=astral&logoColor=white&cacheSeconds=900)](https://github.com/astral-sh/ty)

**eztuf** is a library for automated application updates built on
[python-tuf](https://github.com/theupdateframework/python-tuf), the reference
implementation of [The Update Framework (TUF)](https://theupdateframework.io/).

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

| Section                                                | Description                                       |
| :----------------------------------------------------- | :------------------------------------------------ |
| [Getting Started](getting-started.md)                  | Install eztuf and find your way in the docs.      |
| [Concepts](concepts/index.md)                          | How updates, archives, patches and channels work. |
| [Repository Workflow](guides/repository.md)            | Create a repository and publish releases.         |
| [Client Usage](guides/client.md)                       | Make an application update itself.                |
| [Key Files](key-files.md)                              | Format and location of the signing key files.     |
| [Migrating from tufup](guides/migrating-from-tufup.md) | What changes for tufup users.                     |
| [API Reference](api/index.md)                          | Public modules, generated from docstrings.        |
| [CLI Reference](cli/index.md)                          | The `eztuf` command and its options.              |
| [Examples](examples/index.md)                          | Runnable repository and client scripts.           |
| [Origin & Credits](origin.md)                          | Where eztuf comes from and why the fork exists.   |
| [Roadmap](roadmap.md)                                  | What the port delivered and what comes next.      |
| [Development](development.md)                          | Set up a local environment and run the checks.    |
| [Architecture](architecture.md)                        | Import graph of the package, generated from code. |
| [Coverage](coverage.md)                                | Test coverage report.                             |
| [Changelog](changelog.md)                              | Release history, generated from commits.          |

## 📄 License

MIT. See [LICENSE](https://github.com/neuraaak/eztuf/blob/main/LICENSE).
