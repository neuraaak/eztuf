# Getting started

Install eztuf and check that the package imports.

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

## ✅ Result

The version number prints. Version 0.0.1 exposes only `__version__`: the
update API arrives with the port of tufup, described in the
[roadmap](roadmap.md).
