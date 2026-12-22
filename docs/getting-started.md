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

### 3. See a release cycle

Four commands create a repository, publish two releases and renew a signature.
The panel shows the signed metadata and the files found on disk after each one.

--8<-- "includes/release-demo.md"

This is a real run of the `eztuf` command, with the folder path shortened. The
root key gets a password, which the terminal does not show.
{ .ez-demo__caption }

### 4. Pick your side

- **Publishing updates**: read the [Concepts](concepts/index.md), then the
  [Repository workflow](guides/repository.md).
- **Updating an application**: follow [Client usage](guides/client.md).
- **Coming from tufup**: see [Migrating from tufup](guides/migrating-from-tufup.md).

## ✅ Result

eztuf is installed. Next, [write the code for your own
project](examples/index.md#build-your-own-example), or run a complete
repository and client locally with the [examples](examples/index.md).
