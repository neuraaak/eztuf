"""GUI handoff and startup-only fallback, without launching a desktop."""

import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from eztuf import updater
from eztuf.types import GuiBackground, GuiButtons, GuiLanguage, GuiLayout


@pytest.fixture
def staging(tmp_path, monkeypatch):
    monkeypatch.setattr(updater, "_active_gui", None)
    source, destination = tmp_path / "source", tmp_path / "destination"
    source.mkdir()
    destination.mkdir()
    binary = tmp_path / "eztuf-updater-gui"
    binary.write_bytes(b"trusted bundled binary")
    monkeypatch.setattr(updater, "get_updater_path", lambda **_kwargs: binary)
    monkeypatch.setattr(
        updater.tempfile, "mkdtemp", lambda **_kwargs: str(tmp_path / "job")
    )
    (tmp_path / "job").mkdir()
    return source, destination, tmp_path / "job"


def test_accepted_handoff_keeps_gate_and_exits_only_after_startup(staging, monkeypatch):
    source, destination, job = staging
    process = Mock()
    register = Mock()
    start = Mock(return_value=process)
    monkeypatch.setattr(updater, "_start_gui", start)
    monkeypatch.setattr(updater.atexit, "register", register)
    with pytest.raises(SystemExit) as exit_info:
        updater.install_gui_update(
            source,
            destination,
            auto_start=True,
            app_name="Example",
            restart_command=["/app/example", "--flag"],
        )
    assert exit_info.value.code == 0
    request = json.loads((job / "request.json").read_text())
    assert request["source"] == str(source)
    assert request["destination"] == str(destination)
    assert request["protocol"] == 1
    assert request["restart"] == ["/app/example", "--flag"]
    assert request["auto_start"] is True
    assert (job / "eztuf-updater-gui").read_bytes() == b"trusted bundled binary"
    register.assert_called_once_with(updater._release_gate, process)
    process.stdin.close.assert_not_called()
    assert list(destination.iterdir()) == []


@pytest.mark.parametrize(
    ("frozen", "argv", "original", "expected"),
    [
        (
            True,
            ["app.exe", "--do-something", 'space & "quotes"', ""],
            ["bootloader-argv-is-not-used"],
            ["--do-something", 'space & "quotes"', ""],
        ),
        (
            False,
            ["src/main.py", "--do-something"],
            ["python", "-X", "utf8", "src/main.py", "--do-something"],
            ["-X", "utf8", "src/main.py", "--do-something"],
        ),
        (
            False,
            ["/package/__main__.py", "--do-something"],
            ["python", "-m", "my_app", "--do-something"],
            ["-m", "my_app", "--do-something"],
        ),
        (
            False,
            ["-c", "--flag"],
            ["python", "-c", "import my_app; my_app.main()", "--flag"],
            ["-c", "import my_app; my_app.main()", "--flag"],
        ),
    ],
)
def test_default_restart_preserves_invocation_and_working_directory(
    staging, monkeypatch, tmp_path, frozen, argv, original, expected
):
    source, destination, job = staging
    executable = str(tmp_path / "app with spaces.exe")
    monkeypatch.setattr(updater.sys, "frozen", frozen, raising=False)
    monkeypatch.setattr(updater.sys, "executable", executable)
    monkeypatch.setattr(updater.sys, "argv", argv)
    monkeypatch.setattr(updater.sys, "orig_argv", original)
    working = tmp_path / "working directory"
    working.mkdir()
    monkeypatch.chdir(working)
    monkeypatch.setattr(updater, "_start_gui", Mock(return_value=None))
    assert updater.install_gui_update(source, destination) is False
    request = json.loads((job / "request.json").read_text())
    assert request["restart"] == [executable, *expected]
    assert request["restart_cwd"] == str(working)


@pytest.mark.parametrize(
    "command",
    [[], ["C:/app/app.exe", "--do-something", "--but-not-like-that", "", "a & b"]],
)
def test_restart_override_is_exact_and_empty_list_disables_it(
    staging, monkeypatch, command
):
    source, destination, job = staging
    monkeypatch.setattr(updater, "_start_gui", Mock(return_value=None))
    monkeypatch.setattr(updater.sys, "executable", "")
    assert (
        updater.install_gui_update(source, destination, restart_command=command)
        is False
    )
    assert json.loads((job / "request.json").read_text())["restart"] == command


def test_missing_automatic_restart_executable_requires_an_override(
    staging, monkeypatch
):
    source, destination, _ = staging
    monkeypatch.setattr(updater.sys, "executable", "")
    start = Mock()
    monkeypatch.setattr(updater, "_start_gui", start)
    with pytest.raises(ValueError, match="provide restart_command"):
        updater.install_gui_update(source, destination)
    start.assert_not_called()


def test_cancelled_window_keeps_application_running(staging, monkeypatch):
    source, destination, _ = staging
    monkeypatch.setattr(updater, "_start_gui", Mock(return_value=None))
    fallback = Mock()
    assert (
        updater.install_gui_update(
            source, destination, fallback=fallback, confirm=lambda _prompt: False
        )
        is False
    )
    fallback.assert_not_called()


@pytest.mark.parametrize("outcome", [None, True, False])
def test_missing_gui_falls_back_before_any_files_are_changed(
    staging, monkeypatch, outcome
):
    source, destination, _ = staging
    monkeypatch.setattr(
        updater, "get_updater_path", Mock(side_effect=FileNotFoundError("missing"))
    )
    fallback = Mock(return_value=outcome)
    assert updater.install_gui_update(
        source, destination, auto_start=True, fallback=fallback
    ) is (outcome is not False)
    fallback.assert_called_once_with(src_dir=source, dst_dir=destination)
    assert list(destination.iterdir()) == []


def test_fallback_still_requests_confirmation(staging, monkeypatch):
    source, destination, _ = staging
    monkeypatch.setattr(
        updater, "get_updater_path", Mock(side_effect=FileNotFoundError("missing"))
    )
    monkeypatch.setattr("builtins.input", lambda _prompt: "n")
    fallback = Mock()
    assert (
        updater.install_gui_update(
            source, destination, fallback=fallback, confirm=lambda _prompt: False
        )
        is False
    )
    fallback.assert_not_called()


@pytest.mark.parametrize(
    "options",
    [
        {"theme": "invalid"},
        {"accent": "bad"},
        {"language": "de"},
        {"buttons": "round"},
        {"background": "stars"},
        {"layout": "banner"},
        {"startup_timeout": 0},
        {"restart_command": "unsafe shell string"},
        {"restart_command": [""]},
        {"restart_command": ["app", "nul\0argument"]},
    ],
)
def test_bad_options_do_not_launch_or_fall_back(staging, monkeypatch, options):
    source, destination, _ = staging
    start, fallback = Mock(), Mock()
    monkeypatch.setattr(updater, "_start_gui", start)
    with pytest.raises(
        ValueError,
        match=r"theme|accent|language|buttons|background|layout|restart|timeout",
    ):
        updater.install_gui_update(source, destination, fallback=fallback, **options)
    start.assert_not_called()
    fallback.assert_not_called()


def _appearance(staging, monkeypatch, **options):
    source, destination, _ = staging
    start = Mock(return_value=None)
    monkeypatch.setattr(updater, "_start_gui", start)
    assert updater.install_gui_update(source, destination, **options) is False
    arguments = start.call_args.args[2]
    return dict(zip(arguments[::2], arguments[1::2], strict=True))


def test_default_appearance_leaves_the_language_to_the_window(staging, monkeypatch):
    assert _appearance(staging, monkeypatch) == {
        "--theme": "system",
        "--accent": "#6C63FF",
        "--layout": "classic",
        "--buttons": "rounded",
        "--background": "plain",
    }


def test_appearance_reaches_the_window_with_an_absolute_icon(
    staging, monkeypatch, tmp_path
):
    (tmp_path / "icon.png").write_bytes(b"icon")
    monkeypatch.chdir(tmp_path)
    appearance = _appearance(
        staging,
        monkeypatch,
        language="fr",
        buttons="pill",
        icon="icon.png",
        background="orbits",
        layout="compact",
    )
    assert appearance["--language"] == "fr"
    assert appearance["--buttons"] == "pill"
    assert appearance["--background"] == "orbits"
    assert appearance["--layout"] == "compact"
    assert appearance["--icon"] == str((tmp_path / "icon.png").resolve())


def test_missing_icon_is_reported_without_blocking_the_update(
    staging, monkeypatch, tmp_path, caplog
):
    appearance = _appearance(staging, monkeypatch, icon=tmp_path / "missing.png")
    assert "--icon" not in appearance
    assert "icon ignored" in caplog.text


@pytest.mark.parametrize(
    ("names", "module"),
    [
        (GuiLanguage, "i18n.rs"),
        (GuiLayout, "config.rs"),
        (GuiButtons, "config.rs"),
        (GuiBackground, "background.rs"),
    ],
)
def test_the_window_knows_every_name_accepted_by_python(names, module):
    source = Path(__file__).parents[1] / "src/updater/gui/src" / module
    code = source.read_text(encoding="utf-8")
    for name in set(names.__value__.__args__) - {"system"}:
        assert f'"{name}"' in code


def test_failed_installation_never_uses_legacy_fallback(staging, monkeypatch):
    source, destination, _ = staging
    monkeypatch.setattr(
        updater, "_start_gui", Mock(side_effect=RuntimeError("installation failed"))
    )
    fallback = Mock()
    with pytest.raises(RuntimeError, match="installation failed"):
        updater.install_gui_update(
            source, destination, fallback=fallback, confirm=lambda _prompt: False
        )
    fallback.assert_not_called()


def test_timeout_stops_child_before_releasing_lifetime_gate(tmp_path, monkeypatch):
    process = Mock()
    process.poll.return_value = None
    monkeypatch.setattr(updater.subprocess, "Popen", Mock(return_value=process))
    monkeypatch.setattr(updater.time, "monotonic", Mock(side_effect=[0, 20]))
    with pytest.raises(updater.GuiStartupError, match="timed out"):
        updater._start_gui(Path("binary"), tmp_path / "request.json", [], 15)
    process.kill.assert_called_once()
    process.wait.assert_called_once()
    process.stdin.close.assert_called_once()


def test_startup_waits_for_explicit_acceptance(tmp_path, monkeypatch):
    process = Mock()
    process.poll.return_value = None
    monkeypatch.setattr(updater.subprocess, "Popen", Mock(return_value=process))
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"protocol": 1, "state": "ready"}))
    monkeypatch.setattr(
        updater.time,
        "sleep",
        lambda _delay: state.write_text(
            json.dumps({"protocol": 1, "state": "accepted"})
        ),
    )
    assert (
        updater._start_gui(Path("binary"), tmp_path / "request.json", [], 15) is process
    )
    process.kill.assert_not_called()
    process.stdin.close.assert_not_called()


def test_active_accepted_handoff_prevents_a_second_installer(staging, monkeypatch):
    source, destination, _ = staging
    active = Mock()
    active.poll.return_value = None
    monkeypatch.setattr(updater, "_active_gui", active)
    fallback = Mock()
    with pytest.raises(RuntimeError, match="already active"):
        updater.install_gui_update(
            source, destination, fallback=fallback, confirm=lambda _prompt: False
        )
    fallback.assert_not_called()


def test_cancelled_window_is_detected_even_before_first_ready_poll(
    tmp_path, monkeypatch
):
    process = Mock(returncode=0)
    process.poll.return_value = 0
    monkeypatch.setattr(updater.subprocess, "Popen", Mock(return_value=process))
    (tmp_path / "state.json").write_text(json.dumps({"protocol": 1, "state": "ready"}))
    assert updater._start_gui(Path("binary"), tmp_path / "request.json", [], 15) is None
    process.kill.assert_not_called()


def test_exit_after_acceptance_never_becomes_a_startup_fallback(tmp_path, monkeypatch):
    process = Mock(returncode=1)
    process.poll.return_value = 1
    monkeypatch.setattr(updater.subprocess, "Popen", Mock(return_value=process))
    (tmp_path / "state.json").write_text(
        json.dumps({"protocol": 1, "state": "accepted"})
    )
    with pytest.raises(RuntimeError) as error:
        updater._start_gui(Path("binary"), tmp_path / "request.json", [], 15)
    assert not isinstance(error.value, updater.GuiStartupError)
    process.stdin.close.assert_called_once()


def test_default_legacy_flags_do_not_disable_the_gui(staging, monkeypatch):
    source, destination, _ = staging
    start, fallback = Mock(return_value=None), Mock()
    monkeypatch.setattr(updater, "_start_gui", start)
    updater.install_gui_update(
        source,
        destination,
        fallback=fallback,
        purge_dst_dir=False,
        exclude_from_purge=[],
        as_admin=False,
    )
    start.assert_called_once()
    fallback.assert_not_called()


def test_purge_uses_only_the_legacy_backend_before_launch(staging, monkeypatch):
    source, destination, _ = staging
    start, fallback = Mock(), Mock()
    monkeypatch.setattr(updater, "_start_gui", start)
    updater.install_gui_update(
        source, destination, fallback=fallback, purge_dst_dir=True, auto_start=True
    )
    start.assert_not_called()
    fallback.assert_called_once_with(
        src_dir=source, dst_dir=destination, purge_dst_dir=True
    )
