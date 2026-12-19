"""Checks for collecting Rust updater binaries without a Rust compiler."""

import hashlib
import importlib.util
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".scripts/build/build_updater.py"
SPEC = importlib.util.spec_from_file_location("build_updater", SCRIPT)
assert SPEC is not None
assert SPEC.loader is not None
builder = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(builder)


@pytest.mark.parametrize(
    ("target", "suffix"),
    [
        ("x86_64-pc-windows-msvc", ".exe"),
        ("x86_64-unknown-linux-gnu", ""),
    ],
)
def test_collects_both_binaries_with_checksums_and_permissions(
    tmp_path, target, suffix
):
    release = tmp_path / "build/updater" / target / "release"
    release.mkdir(parents=True)
    for binary in ["eztuf-updater", "eztuf-updater-gui"]:
        path = release / f"{binary}{suffix}"
        path.write_bytes(binary.encode())
        path.chmod(0o755)
    with (
        patch.object(builder, "PROJECT_ROOT", tmp_path),
        patch.object(builder.shutil, "which", return_value="/tools/cargo"),
        patch.object(builder.subprocess, "run") as run,
    ):
        output = builder.build(target, "all")
    assert run.call_count == 2
    assert output == tmp_path / "bin" / target
    for binary in ["eztuf-updater", "eztuf-updater-gui"]:
        artifact = output / f"{binary}{suffix}"
        assert artifact.read_bytes() == binary.encode()
        assert artifact.stat().st_mode == (release / artifact.name).stat().st_mode
        digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
        assert artifact.with_name(f"{artifact.name}.sha256").read_text() == (
            f"{digest}  {artifact.name}\n"
        )


def test_failed_build_does_not_collect_artifacts(tmp_path):
    with (
        patch.object(builder, "PROJECT_ROOT", tmp_path),
        patch.object(builder.shutil, "which", return_value="/tools/cargo"),
        patch.object(
            builder.subprocess,
            "run",
            side_effect=subprocess.CalledProcessError(1, "cargo"),
        ),
        pytest.raises(subprocess.CalledProcessError),
    ):
        builder.build("x86_64-unknown-linux-gnu", "all")
    assert not (tmp_path / "bin").exists()
