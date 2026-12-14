# Eztuf

[![PyPI version](https://img.shields.io/pypi/v/eztuf?style=flat&logo=pypi&logoColor=white)](https://pypi.org/project/eztuf/)
[![Python versions](https://img.shields.io/pypi/pyversions/eztuf?style=flat&logo=python&logoColor=white)](https://pypi.org/project/eztuf/)
[![PyPI status](https://img.shields.io/pypi/status/eztuf?style=flat&logo=pypi&logoColor=white)](https://pypi.org/project/eztuf/)
[![License](https://img.shields.io/badge/license-MIT-green?style=flat&logo=github&logoColor=white)](https://github.com/neuraaak/eztuf/blob/main/LICENSE)
[![CI](https://img.shields.io/github/actions/workflow/status/neuraaak/eztuf/02-tag-sync.yml?branch=main&style=flat&label=ci&logo=githubactions&logoColor=white)](https://github.com/neuraaak/eztuf/actions/workflows/02-tag-sync.yml?query=branch%3Amain)
[![Docs](https://img.shields.io/badge/docs-GitHub%20Pages-blue?style=flat&logo=materialformkdocs&logoColor=white)](https://neuraaak.github.io/eztuf/)
[![uv](https://img.shields.io/badge/package%20manager-uv-DE5FE9?style=flat&logo=uv&logoColor=white)](https://github.com/astral-sh/uv)
[![linter](https://img.shields.io/badge/linter-ruff-D7FF64?style=flat&logo=ruff&logoColor=white)](https://github.com/astral-sh/ruff)
[![type checker](https://img.shields.io/badge/type%20checker-ty-261230?style=flat&logo=astral&logoColor=white)](https://github.com/astral-sh/ty)

**eztuf** is a library for automated application updates built on
[python-tuf](https://github.com/theupdateframework/python-tuf), the reference
implementation of [The Update Framework (TUF)](https://theupdateframework.io/).

!!! warning "Status: 0.0.1 reserves the package name"
    This release ships no update logic yet. The first functional release will
    port tufup to recent python-tuf versions. See the [roadmap](roadmap.md).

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

| Section                                 | Description                                         |
| :-------------------------------------- | :-------------------------------------------------- |
| [Getting Started](getting-started.md)   | Install eztuf and check the installed version.      |
| [Key Files](key-files.md)               | Format and location of the signing key files.       |
| [Origin & Credits](origin.md)           | Where eztuf comes from and why the fork exists.     |
| [Roadmap](roadmap.md)                   | What the first functional releases will bring.      |
| [Development](development.md)           | Set up a local environment and run the checks.      |
| [Architecture](architecture.md)         | Import graph of the package, generated from code.   |
| [Coverage](coverage.md)                 | Test coverage report.                               |
| [Changelog](changelog.md)               | Release history, generated from commits.            |

## 📄 License

MIT. See [LICENSE](https://github.com/neuraaak/eztuf/blob/main/LICENSE).
