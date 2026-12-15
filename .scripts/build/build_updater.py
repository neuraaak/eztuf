"""Build and collect standalone Rust updater release binaries."""

import argparse
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
COMPONENTS = {
    "cli": ("src/updater/Cargo.toml", "eztuf-updater"),
    "gui": ("src/updater/gui/Cargo.toml", "eztuf-updater-gui"),
}


def build(target: str, component: str) -> Path:
    """Compile selected components before collecting binaries and checksums."""
    output = PROJECT_ROOT / "bin" / target
    target_dir = PROJECT_ROOT / "build" / "updater"
    cargo = shutil.which("cargo")
    if cargo is None:
        raise FileNotFoundError("cargo is required; install the Rust toolchain.")
    binaries = []
    for name, (manifest, binary) in COMPONENTS.items():
        if component != "all" and name != component:
            continue
        subprocess.run(
            [
                cargo,
                "build",
                "--manifest-path",
                str(PROJECT_ROOT / manifest),
                "--locked",
                "--release",
                "--bin",
                binary,
                "--target",
                target,
                "--target-dir",
                str(target_dir),
            ],
            cwd=PROJECT_ROOT,
            check=True,
        )
        suffix = ".exe" if "windows" in target.split("-") else ""
        binaries.append(target_dir / target / "release" / f"{binary}{suffix}")

    output.mkdir(parents=True, exist_ok=True)
    for binary in binaries:
        destination = output / binary.name
        shutil.copy2(binary, destination)
        digest = hashlib.sha256(destination.read_bytes()).hexdigest()
        destination.with_name(f"{destination.name}.sha256").write_text(
            f"{digest}  {destination.name}\n", encoding="ascii", newline="\n"
        )
        print(destination)
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--component", choices=["all", *COMPONENTS], default="all")
    parser.add_argument(
        "--target", help="Rust target triple (default: the installed compiler's host)"
    )
    args = parser.parse_args()
    try:
        target = args.target
        if target is None:
            rustc = shutil.which("rustc")
            if rustc is None:
                raise FileNotFoundError(
                    "rustc is required; install the Rust toolchain."
                )
            version = subprocess.run(
                [rustc, "-vV"], check=True, capture_output=True, text=True
            ).stdout
            target = next(
                line.removeprefix("host: ")
                for line in version.splitlines()
                if line.startswith("host: ")
            )
        if not target or not all(char.isalnum() or char in "-_" for char in target):
            raise ValueError("Invalid Rust target triple.")
        build(target, args.component)
    except (OSError, subprocess.CalledProcessError, ValueError, StopIteration) as error:
        print(f"Updater build failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
