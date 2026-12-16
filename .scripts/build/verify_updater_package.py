"""Verify native updater resources in release wheels and source archives."""

import hashlib
import stat
import sys
import tarfile
import zipfile
from pathlib import Path

TARGETS = {
    "x86_64-pc-windows-msvc": ".exe",
    "x86_64-unknown-linux-gnu": "",
}


def verify(path: Path) -> None:
    """Reject missing, corrupt or non-executable release resources."""
    files = {}
    if path.suffix == ".whl":
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() is not None:
                raise ValueError(f"Corrupt wheel: {path}")
            for entry in archive.infolist():
                if entry.filename.startswith("eztuf/bin/") and not entry.is_dir():
                    files[entry.filename.removeprefix("eztuf/")] = (
                        archive.read(entry),
                        entry.external_attr >> 16,
                    )
    else:
        with tarfile.open(path) as archive:
            for entry in archive.getmembers():
                relative = entry.name.partition("/")[2]
                if relative.startswith("bin/") and entry.isfile():
                    stream = archive.extractfile(entry)
                    if stream is None:
                        raise ValueError(f"Unreadable resource: {entry.name}")
                    with stream:
                        files[relative] = (stream.read(), entry.mode)

    for target, suffix in TARGETS.items():
        for binary in ["eztuf-updater", "eztuf-updater-gui"]:
            name = f"{binary}{suffix}"
            resource = f"bin/{target}/{name}"
            if resource not in files or f"{resource}.sha256" not in files:
                raise ValueError(f"Missing updater binary or checksum: {resource}")
            content, mode = files[resource]
            magic = b"MZ" if suffix else b"\x7fELF"
            if not content.startswith(magic):
                raise ValueError(f"Unexpected executable format: {resource}")
            digest = hashlib.sha256(content).hexdigest()
            expected = f"{digest}  {name}\n".encode("ascii")
            if files[f"{resource}.sha256"][0] != expected:
                raise ValueError(f"Checksum mismatch: {resource}")
            if not suffix and not mode & stat.S_IXUSR:
                raise ValueError(f"Linux executable bit missing: {resource}")
    if "bin/.gitignore" in files:
        raise ValueError("Build placeholder must not be distributed")
    print(f"Updater resources verified: {path}")


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: verify_updater_package.py WHEEL [SDIST ...]", file=sys.stderr)
        return 1
    try:
        for argument in sys.argv[1:]:
            verify(Path(argument))
    except (OSError, ValueError, tarfile.TarError, zipfile.BadZipFile) as error:
        print(f"Package verification failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
