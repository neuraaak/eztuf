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

<img src="https://raw.githubusercontent.com/neuraaak/eztuf/main/assets/branding/logo.svg" alt="eztuf logo" width="128">

**eztuf** is a library for automated application updates built on
[python-tuf](https://github.com/theupdateframework/python-tuf), the reference
implementation of [The Update Framework (TUF)](https://theupdateframework.io/).

> **Status: stable.** Version 1.0 establishes the documented Python API as
> stable for the 1.x series. Python 3.13+ is tested on Windows, Linux
> and macOS. The optional Rust installer is stable on Windows and Linux; it has
> no macOS binary.

Upgrading from an earlier release? Review the
[0.5 migration guide](docs/guides/migrating-to-0.5.md). Version 1.0
retains the 0.5 public API and corrects reporting of GUI cancellation.

## 🙏 Origin and credits

eztuf is a fork of [**tufup**](https://github.com/dennisvang/tufup), created
by Dennis ([@dennisvang](https://github.com/dennisvang)) and released under the
MIT license. tufup does all the design work this project builds on.

This fork exists to keep up with recent python-tuf releases: tufup supports
python-tuf up to 4.0, and python-tuf has since reached 7.x. The original
copyright notice is kept in [LICENSE](LICENSE).

## 📦 Installation

```bash
# With uv (recommended)
uv add eztuf

# With pip
pip install eztuf
```

## 🚀 Usage

```python
from eztuf.client import Client

client = Client(
    app_name="my_app",
    app_install_dir=install_dir,
    current_version="1.0",
    metadata_dir=metadata_dir,
    metadata_base_url="https://example.com/metadata/",
    target_dir=target_dir,
    target_base_url="https://example.com/targets/",
    bootstrap=trusted_root_bytes,  # 1.root.json shipped with the app
)
if client.check_for_updates():
    client.download_and_apply_update()
```

The repository side uses the `eztuf` command (`eztuf init`,
`eztuf targets add ...`) or `eztuf.repo.Repository`. Runnable scripts are in
[examples/](examples/).

## 📚 Documentation

The documentation is published at
<https://neuraaak.github.io/eztuf/>: concepts, repository and client guides,
API and CLI reference, and migration notes for tufup users.

## 🛠️ Development

```bash
git clone https://github.com/neuraaak/eztuf.git
cd eztuf
uv sync --group dev
uv run poe check
```

The stable standalone Rust installer lives in
[src/updater/](https://github.com/neuraaak/eztuf/tree/main/src/updater). It has its own
build and tests. Select it from the Python client with
`client.download_and_apply_update(gui=True)`. An optional
[desktop installer](https://github.com/neuraaak/eztuf/tree/main/src/updater/gui)
provides light/dark/system themes, English and French texts, and a configurable
accent color, icon, layout, button shape and background pattern.

## 📄 License

MIT. See [LICENSE](LICENSE).
