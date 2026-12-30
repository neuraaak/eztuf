"""Verify native updater resources in release wheels and source archives."""

import hashlib
import json
import stat
import sys
import tarfile
import zipfile
from pathlib import Path

TARGETS = {
    "x86_64-pc-windows-msvc": ".exe",
    "x86_64-unknown-linux-gnu": "",
}


def verify_sboms(sboms: dict[str, bytes]) -> None:
    for component in ("eztuf-updater", "eztuf-updater-gui"):
        name = f"{component}.cdx.json"
        if name not in sboms:
            raise ValueError(f"Missing native SBOM: {name}")
        data = json.loads(sboms[name])
        if data.get("bomFormat") != "CycloneDX" or data.get("specVersion") != "1.6":
            raise ValueError(f"Invalid native SBOM format: {name}")
        root = data.get("metadata", {}).get("component", {})
        if root.get("name") != component or not root.get("bom-ref"):
            raise ValueError(f"Invalid native SBOM root: {name}")
        references = [
            root["bom-ref"],
            *(item["bom-ref"] for item in data.get("components", [])),
        ]
        if len(references) != len(set(references)):
            raise ValueError(f"Duplicate native SBOM references: {name}")
        known = set(references)
        dependencies = data.get("dependencies", [])
        if {item["ref"] for item in dependencies} != known or any(
            not set(item.get("dependsOn", [])).issubset(known) for item in dependencies
        ):
            raise ValueError(f"Incomplete native SBOM dependency graph: {name}")


def verify_source_names(names: set[str]) -> None:
    exact = {
        "pyproject.toml",
        ".gitignore",
        "PKG-INFO",
        "README.md",
        "LICENSE",
        "hatch_build.py",
        "rust-toolchain.toml",
    }
    for crate in ("src/updater", "src/updater/gui"):
        for required in ("Cargo.toml", "Cargo.lock", "src/main.rs", "src/lib.rs"):
            if f"{crate}/{required}" not in names:
                raise ValueError(f"Missing native source: {crate}/{required}")
        exact.update(
            f"{crate}/{file}" for file in ("Cargo.toml", "Cargo.lock", "README.md")
        )
    for font in ("Inter-Regular.ttf", "Inter-Medium.ttf", "OFL.txt"):
        if f"src/updater/gui/fonts/{font}" not in names:
            raise ValueError(f"Missing updater font file: {font}")
    if "hatch_build.py" not in names or "rust-toolchain.toml" not in names:
        raise ValueError("Source rebuild inputs are missing")
    for name in names:
        if name not in exact and not name.startswith(
            (
                "src/eztuf/",
                "src/updater/src/",
                "src/updater/gui/src/",
                "src/updater/gui/fonts/",
                "bin/",
            )
        ):
            raise ValueError(f"Unexpected source archive member: {name}")


def verify(path: Path) -> None:
    """Reject missing, corrupt or non-executable release resources."""
    files = {}
    if path.suffix == ".whl":
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() is not None:
                raise ValueError(f"Corrupt wheel: {path}")
            sboms = {
                entry.filename.rsplit("/", 1)[-1]: archive.read(entry)
                for entry in archive.infolist()
                if ".dist-info/sboms/" in entry.filename and not entry.is_dir()
            }
            verify_sboms(sboms)
            for entry in archive.infolist():
                if entry.filename.startswith("eztuf/bin/") and not entry.is_dir():
                    files[entry.filename.removeprefix("eztuf/")] = (
                        archive.read(entry),
                        entry.external_attr >> 16,
                    )
    else:
        with tarfile.open(path) as archive:
            names = {
                entry.name.partition("/")[2]
                for entry in archive.getmembers()
                if entry.isfile()
            }
            verify_source_names(names)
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
