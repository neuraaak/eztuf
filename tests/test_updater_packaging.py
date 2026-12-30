"""Release checks for bundled updater resources."""

import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import tarfile
import tomllib
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "verify_updater_package", ROOT / ".scripts/build/verify_updater_package.py"
)
assert SPEC is not None
assert SPEC.loader is not None
verifier = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verifier)


BUILD_SPEC = importlib.util.spec_from_file_location(
    "hatch_build", ROOT / "hatch_build.py"
)
assert BUILD_SPEC is not None
assert BUILD_SPEC.loader is not None
build_hook = importlib.util.module_from_spec(BUILD_SPEC)
BUILD_SPEC.loader.exec_module(build_hook)


def sboms():
    for relative in build_hook.NATIVE_CRATES:
        bom = build_hook.cargo_sbom(ROOT / relative)
        name = bom["metadata"]["component"]["name"]
        yield (
            f"{name}.cdx.json",
            (json.dumps(bom, sort_keys=True, indent=2) + "\n").encode(),
        )


def resources():
    for target, suffix in verifier.TARGETS.items():
        for binary in ["eztuf-updater", "eztuf-updater-gui"]:
            name = f"{binary}{suffix}"
            content = (b"MZ" if suffix else b"\x7fELF") + binary.encode()
            resource = f"bin/{target}/{name}"
            digest = hashlib.sha256(content).hexdigest()
            yield resource, content, 0o755
            yield f"{resource}.sha256", f"{digest}  {name}\n".encode(), 0o644


@pytest.mark.parametrize("problem", ["missing", "corrupt", "permissions", None])
def test_release_wheel_verification(tmp_path, problem):
    wheel = tmp_path / "eztuf.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        for name, content in sboms():
            archive.writestr(f"eztuf-0.0.0.dist-info/sboms/{name}", content)
        for resource, content, mode in resources():
            linux_binary = "linux" in resource and not resource.endswith(".sha256")
            if linux_binary:
                if problem == "missing":
                    continue
                if problem == "corrupt":
                    content += b"changed"
                if problem == "permissions":
                    mode = 0o644
            entry = zipfile.ZipInfo(f"eztuf/{resource}")
            entry.external_attr = mode << 16
            archive.writestr(entry, content)
    if problem is None:
        verifier.verify(wheel)
    else:
        with pytest.raises(
            ValueError,
            match=r"missing|Missing|Checksum|digest|executable|hash|binary|manifest|resource",
        ):
            verifier.verify(wheel)


@pytest.mark.slow
@pytest.mark.integration
@pytest.mark.skipif(
    sys.platform == "win32", reason="Requires POSIX executable permissions"
)
def test_hatchling_includes_ignored_binaries_and_sdist_rebuild(tmp_path):
    pytest.importorskip("hatchling")
    for name in [
        "pyproject.toml",
        "README.md",
        "LICENSE",
        ".gitignore",
        "hatch_build.py",
        "rust-toolchain.toml",
    ]:
        shutil.copy2(ROOT / name, tmp_path / name)
    package = tmp_path / "src/eztuf"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text(
        "from .updater import get_updater_path\n", encoding="utf-8"
    )
    for module in ("types.py", "updater.py"):
        shutil.copy2(ROOT / "src/eztuf" / module, package / module)
    for crate in ("src/updater", "src/updater/gui"):
        destination = tmp_path / crate
        destination.mkdir(parents=True, exist_ok=True)
        for name in ("Cargo.toml", "Cargo.lock", "README.md"):
            shutil.copy2(ROOT / crate / name, destination / name)
        shutil.copytree(ROOT / crate / "src", destination / "src")
    fonts = "src/updater/gui/fonts"
    shutil.copytree(ROOT / fonts, tmp_path / fonts)
    for name in (
        "tests/data/keystore/fixture",
        ".github/workflows/test.yml",
        ".scripts/unwanted.py",
        "uv.lock",
    ):
        unwanted = tmp_path / name
        unwanted.parent.mkdir(parents=True, exist_ok=True)
        unwanted.write_text("must not ship", encoding="utf-8")
    binary_dir = tmp_path / "bin"
    binary_dir.mkdir()
    shutil.copy2(ROOT / "bin/.gitignore", binary_dir / ".gitignore")
    for resource, content, mode in resources():
        destination = tmp_path / resource
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
        destination.chmod(mode)
    subprocess.run(
        [sys.executable, "-m", "hatchling", "build"], cwd=tmp_path, check=True
    )
    wheel = next((tmp_path / "dist").glob("*.whl"))
    sdist = next((tmp_path / "dist").glob("*.tar.gz"))
    verifier.verify(wheel)
    verifier.verify(sdist)
    with tarfile.open(sdist) as archive:
        members = {
            entry.name.partition("/")[2]
            for entry in archive.getmembers()
            if entry.isfile()
        }
    assert not any(
        name.startswith(("tests/", ".github/", ".scripts/")) or name == "uv.lock"
        for name in members
    )
    with zipfile.ZipFile(wheel) as archive:
        embedded = {
            entry.filename.rsplit("/", 1)[-1]: archive.read(entry)
            for entry in archive.infolist()
            if ".dist-info/sboms/" in entry.filename
        }
        record = archive.read(
            next(
                name
                for name in archive.namelist()
                if name.endswith(".dist-info/RECORD")
            )
        ).decode()
        assert any(
            name.endswith(".dist-info/licenses/src/updater/gui/fonts/OFL.txt")
            for name in archive.namelist()
        )
    assert embedded == dict(sboms())
    assert all(f"/sboms/{name}" in record for name in embedded)

    installed = tmp_path / "installed"
    with zipfile.ZipFile(wheel) as archive:
        # ZipFile contains only the wheel built by this test.
        archive.extractall(installed)  # noqa: S202
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from pathlib import Path; from eztuf import get_updater_path; "
            "targets = ['x86_64-pc-windows-msvc', 'x86_64-unknown-linux-gnu']; "
            "paths = [get_updater_path(target, gui=gui) "
            "for target in targets for gui in [False, True]]; "
            "assert all(path.is_file() and Path.cwd() in path.parents for path in paths)",
        ],
        cwd=installed,
        check=True,
    )

    unpacked = tmp_path / "unpacked"
    unpacked.mkdir()
    tar = shutil.which("tar")
    assert tar is not None
    subprocess.run([tar, "-xf", str(sdist), "-C", str(unpacked)], check=True)
    source = next(unpacked.iterdir())
    subprocess.run(
        [sys.executable, "-m", "hatchling", "build", "-t", "wheel"],
        cwd=source,
        check=True,
    )
    verifier.verify(next((source / "dist").glob("*.whl")))


@pytest.mark.slow
@pytest.mark.integration
@pytest.mark.skipif(sys.platform != "linux", reason="Linux release binary smoke test")
def test_installed_native_binaries_start_from_release_wheel(tmp_path):
    native = ROOT / "bin/x86_64-unknown-linux-gnu"
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    wheels = sorted((ROOT / "dist").glob(f"eztuf-{version}-*.whl"))
    if not wheels or not (native / "eztuf-updater-gui").is_file():
        pytest.skip("Build native binaries and a wheel before this release check")
    installed = tmp_path / "installed"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--no-index",
            "--no-deps",
            "--target",
            str(installed),
            str(wheels[0]),
        ],
        check=True,
    )
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from pathlib import Path; import os, subprocess; "
            "from eztuf import get_updater_path; "
            "paths = [get_updater_path(gui=gui) for gui in [False, True]]; "
            "assert all(path.is_relative_to(Path.cwd()) for path in paths); "
            "assert all(os.access(path, os.X_OK) for path in paths); "
            "[subprocess.run([str(path), '--help'], check=True, "
            "capture_output=True, timeout=30) for path in paths]",
        ],
        cwd=installed,
        check=True,
    )


def test_sbom_inventory_matches_cargo_locks():
    for relative in build_hook.NATIVE_CRATES:
        bom = build_hook.cargo_sbom(ROOT / relative)
        packages = tomllib.loads((ROOT / relative / "Cargo.lock").read_text())[
            "package"
        ]
        expected = {(package["name"], package["version"]) for package in packages}
        actual = {
            (component["name"], component["version"]) for component in bom["components"]
        }
        root = bom["metadata"]["component"]
        actual.add((root["name"], root["version"]))
        assert expected == actual
    verifier.verify_sboms(dict(sboms()))


def test_missing_or_damaged_sbom_is_rejected():
    with pytest.raises(ValueError, match="Missing native SBOM"):
        verifier.verify_sboms({})
    content = dict(sboms())
    bom = json.loads(content["eztuf-updater.cdx.json"])
    bom["dependencies"] = []
    content["eztuf-updater.cdx.json"] = json.dumps(bom).encode()
    with pytest.raises(ValueError, match="Incomplete native SBOM"):
        verifier.verify_sboms(content)
