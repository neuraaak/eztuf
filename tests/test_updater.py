"""Selection of bundled updater binaries, without executing them."""

from unittest.mock import patch

import pytest

import eztuf
from eztuf import updater


@pytest.fixture
def binaries(tmp_path, monkeypatch):
    monkeypatch.setattr(updater, "__file__", str(tmp_path / "updater.py"))
    for target, suffix in [
        ("x86_64-pc-windows-msvc", ".exe"),
        ("x86_64-unknown-linux-gnu", ""),
    ]:
        directory = tmp_path / "bin" / target
        directory.mkdir(parents=True)
        for binary in ["eztuf-updater", "eztuf-updater-gui"]:
            (directory / f"{binary}{suffix}").write_bytes(b"bundled resource")
    return tmp_path / "bin"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("system", "machine", "target"),
    [
        ("Windows", "AMD64", "x86_64-pc-windows-msvc"),
        ("Windows", "x86_64", "x86_64-pc-windows-msvc"),
        ("Linux", "x86_64", "x86_64-unknown-linux-gnu"),
    ],
)
def test_detects_host_target(binaries, system, machine, target):
    with (
        patch.object(updater.platform, "system", return_value=system),
        patch.object(updater.platform, "machine", return_value=machine),
        patch.object(updater.platform, "libc_ver", return_value=("glibc", "2.35")),
    ):
        path = eztuf.get_updater_path()
    assert path.parent == binaries / target
    assert path.name == (
        "eztuf-updater.exe" if system == "Windows" else "eztuf-updater"
    )


@pytest.mark.unit
@pytest.mark.parametrize("gui", [False, True])
@pytest.mark.parametrize(
    ("target", "suffix"),
    [("x86_64-pc-windows-msvc", ".exe"), ("x86_64-unknown-linux-gnu", "")],
)
def test_explicit_target_ignores_host_and_selects_component(
    binaries, gui, target, suffix
):
    with patch.object(
        updater.platform, "system", side_effect=AssertionError("Host queried")
    ):
        path = eztuf.get_updater_path(target, gui=gui)
    name = "eztuf-updater-gui" if gui else "eztuf-updater"
    assert path == binaries / target / f"{name}{suffix}"
    assert path.read_bytes() == b"bundled resource"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("system", "machine"),
    [
        ("Darwin", "x86_64"),
        ("Linux", "aarch64"),
        ("Windows", "ARM64"),
        ("Windows", "x86"),
    ],
)
def test_rejects_unsupported_host(system, machine):
    with (
        patch.object(updater.platform, "system", return_value=system),
        patch.object(updater.platform, "machine", return_value=machine),
        pytest.raises(ValueError, match="No bundled updater"),
    ):
        eztuf.get_updater_path()


@pytest.mark.unit
@pytest.mark.parametrize("libc", ["musl", ""])
def test_rejects_non_glibc_linux(libc):
    with (
        patch.object(updater.platform, "system", return_value="Linux"),
        patch.object(updater.platform, "machine", return_value="x86_64"),
        patch.object(updater.platform, "libc_ver", return_value=(libc, "")),
        pytest.raises(ValueError, match="requires glibc"),
    ):
        eztuf.get_updater_path()


@pytest.mark.unit
@pytest.mark.parametrize(
    "target", ["", "windows", "../../other", "aarch64-unknown-linux-gnu"]
)
def test_rejects_unknown_targets(target):
    with pytest.raises(ValueError, match="Unsupported updater target"):
        eztuf.get_updater_path(target)


@pytest.mark.unit
@pytest.mark.parametrize("directory", [False, True])
def test_missing_binary_is_reported(tmp_path, monkeypatch, directory):
    monkeypatch.setattr(updater, "__file__", str(tmp_path / "updater.py"))
    if directory:
        (tmp_path / "bin/x86_64-pc-windows-msvc/eztuf-updater.exe").mkdir(parents=True)
    with pytest.raises(FileNotFoundError, match="not included in this installation"):
        eztuf.get_updater_path("x86_64-pc-windows-msvc")
