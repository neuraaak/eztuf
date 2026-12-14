# Getting started

Install eztuf and find the guide for your side of the update cycle.

## 🔧 Prerequisites

- Python 3.13 or later

## 📝 Steps

### 1. Install the package

=== "uv"

    ```bash
    uv add eztuf
    ```

=== "pip"

    ```bash
    pip install eztuf
    ```

### 2. Check the installed version

```python
import eztuf

print(eztuf.__version__)
```

!!! note
    Version 0.0.1, on PyPI today, only reserves the package name and prints
    its version. The update API ships with 0.1.0; until then, install from the
    main branch: `uv add git+https://github.com/neuraaak/eztuf`.

### 3. Pick your side

- **Publishing updates**: read the [Concepts](concepts/index.md), then the
  [Repository workflow](guides/repository.md).
- **Updating an application**: follow [Client usage](guides/client.md).
- **Coming from tufup**: see [Migrating from tufup](guides/migrating-from-tufup.md).

## ✅ Result

eztuf is installed, and the [examples](examples/index.md) let you run a
complete repository and client locally.
