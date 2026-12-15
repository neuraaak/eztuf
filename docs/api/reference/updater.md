# Bundled updater binaries

Release packages include the x86_64 Windows CLI and GUI executables and their
x86_64 GNU/Linux counterparts. Select a resource with:

```python
from eztuf import get_updater_path

native_cli = get_updater_path()
windows_cli = get_updater_path(target="x86_64-pc-windows-msvc")
linux_cli = get_updater_path(target="x86_64-unknown-linux-gnu")
windows_demo = get_updater_path(target="x86_64-pc-windows-msvc", gui=True)
```

Automatic selection uses the running machine's OS and architecture. Linux
selection requires glibc; the published Linux binaries are built on Ubuntu 22.04
and require compatible system libraries (glibc 2.35 or newer, plus the GUI's
graphics libraries). ARM64, macOS and musl Linux have no bundled native binary.

For application packaging, pass the **application's target**, even if it differs
from the build machine. Copy the returned file into the application bundle;
selection does not execute it or change the client's existing installation
backend. The GUI is a prototype that requires `--demo` and performs no installation.

The function returns a path inside an ordinary unpacked wheel installation.
It raises `ValueError` for unsupported targets or hosts and `FileNotFoundError`
when a binary is absent. Source checkouts and incomplete local builds may not
contain the packaged resources. The repository build script writes to root
`bin/`; build and install a wheel to access them through this API.

## API

::: eztuf.updater.get_updater_path
    options:
      show_source: false
      show_root_heading: true
      show_root_full_path: false
      show_signature_annotations: true
      docstring_style: google
