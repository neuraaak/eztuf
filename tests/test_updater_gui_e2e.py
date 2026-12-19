"""Opt-in desktop integration: real TUF client, process handoff and Rust install."""

import contextlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tarfile
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PARENT = r"""
import pathlib, sys, time
from eztuf.client import Client
from eztuf import updater
from tuf.api.exceptions import DownloadHTTPError
root, fixture, binary = map(pathlib.Path, sys.argv[1:4])
updater.get_updater_path = lambda **kwargs: binary
start = updater._start_gui
def trace(*args):
    (root / "job.txt").write_text(str(args[1].parent))
    process = start(*args)
    (root / "gui-pid.txt").write_text(str(process.pid))
    return process
updater._start_gui = trace
client = Client(app_name="example_app", app_install_dir=root / "app",
    current_version="1.0", metadata_dir=root / "metadata",
    metadata_base_url="http://localhost/metadata/", target_dir=root / "cache",
    target_base_url="http://localhost/targets/", extract_dir=root / "staging")
def metadata(rolename, length, version=None):
    if rolename == "root":
        raise DownloadHTTPError(status_code=404, message="no newer fixture root")
    name = f"{version}.{rolename}.json" if version else f"{rolename}.json"
    return (fixture / "metadata" / name).read_bytes()
client._download_metadata = metadata
assert client.check_for_updates(patch=False) is not None
try:
    client.download_and_apply_update(gui=True, skip_confirmation=True, gui_fallback=False,
        restart_command=[])
except SystemExit:
    time.sleep(0.5)
    assert (root / "app" / sys.argv[4]).read_bytes() == b"old"
    (root / "gate-verified.txt").write_text("no write while parent remains alive")
    raise
"""


@pytest.mark.slow
@pytest.mark.integration
@pytest.mark.skipif(
    not os.environ.get("EZTUF_GUI_E2E_BINARY"),
    reason="Requires an explicitly selected GUI binary and a graphical desktop",
)
def test_real_client_handoff_waits_for_parent_and_installs_verified_files(tmp_path):
    binary = Path(os.environ["EZTUF_GUI_E2E_BINARY"]).resolve()
    assert binary.is_file()
    fixture = ROOT / "tests/data/repository"
    for directory in ["app", "metadata", "cache"]:
        (tmp_path / directory).mkdir()
    shutil.copy2(fixture / "metadata/1.root.json", tmp_path / "metadata/root.json")
    for archive in (fixture / "targets").glob("*.tar.gz"):
        shutil.copy2(archive, tmp_path / "cache" / archive.name)
    with tarfile.open(fixture / "targets/example_app-2.0.tar.gz") as archive:
        member = next(member for member in archive.getmembers() if member.isfile())
        stream = archive.extractfile(member)
        assert stream is not None
        with stream:
            expected = stream.read()
        relative = Path(member.name)
    assert not relative.is_absolute()
    assert ".." not in relative.parts
    original = tmp_path / "app" / relative
    original.parent.mkdir(parents=True, exist_ok=True)
    original.write_bytes(b"old")
    (tmp_path / "app/settings.txt").write_text("keep")
    script = tmp_path / "parent.py"
    script.write_text(PARENT)
    try:
        parent = subprocess.run(
            [
                sys.executable,
                str(script),
                str(tmp_path),
                str(fixture),
                str(binary),
                str(relative),
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert parent.returncode == 0, parent.stdout + parent.stderr
        job = Path((tmp_path / "job.txt").read_text())
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            state = json.loads((job / "state.json").read_text())
            if state["state"] in {"completed", "failed"}:
                break
            time.sleep(0.05)
        assert state["state"] == "completed", state
        assert original.read_bytes() == expected
        assert (tmp_path / "app/settings.txt").read_text() == "keep"
        request = json.loads((job / "request.json").read_text())
        assert (Path(request["backup"]) / "originals" / relative).read_bytes() == b"old"
        assert (tmp_path / "gate-verified.txt").is_file()
    finally:
        pid_file = tmp_path / "gui-pid.txt"
        if pid_file.exists():
            with contextlib.suppress(ProcessLookupError):
                os.kill(int(pid_file.read_text()), signal.SIGTERM)
