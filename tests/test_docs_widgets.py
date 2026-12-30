# ///////////////////////////////////////////////////////////////
# EZTUF - Tests for the interactive documentation examples
# Project: eztuf
# ///////////////////////////////////////////////////////////////

"""
Tests for the content of the interactive docs widgets.

They check that the committed fragments match the current library, run the
examples the documentation can produce, and compare the JavaScript renderer
used in the browser with the Python one.
"""

# ///////////////////////////////////////////////////////////////
# IMPORTS
# ///////////////////////////////////////////////////////////////
# Standard library imports
import ast
import json
import pathlib
import re
import runpy
import shlex
import shutil
import subprocess
from unittest.mock import Mock

# Third-party imports
import pytest

# Local imports
import eztuf
from eztuf.client import AuthUrllib3Fetcher, Client
from eztuf.repo import Repository
from tests import TEST_REPO_DIR

# ///////////////////////////////////////////////////////////////
# CONSTANTS
# ///////////////////////////////////////////////////////////////

ROOT = pathlib.Path(__file__).resolve().parent.parent
WIDGETS = runpy.run_path(str(ROOT / ".scripts/dev/generate_docs_widgets.py"))
TASKS = {task["id"]: task for task in WIDGETS["build_tasks"]()}
HOSTILE = "C:\\new\\\"</script>'$(id)' {app_name}\n\u2028é😀"

# ///////////////////////////////////////////////////////////////
# HELPER FUNCTIONS
# ///////////////////////////////////////////////////////////////


def render(task_id, **answers):
    """Render the files of a task."""
    return WIDGETS["render_files"](TASKS[task_id], answers)


def run(source, path="example.py"):
    """Execute an example and return its globals."""
    scope = {"__file__": str(path)}
    exec(compile(source, "<example>", "exec"), scope)  # noqa: S102
    return scope


def run_command(source):
    """Run an ``eztuf`` command line through its entry point."""
    program, *args = shlex.split(source)
    assert program == "eztuf"
    assert eztuf.main(args) == 0


def read_metadata(role):
    path = pathlib.Path("repository/metadata", f"{role}.json")
    return json.loads(path.read_text(encoding="utf-8"))["signed"]


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """Work in an empty folder that holds an application bundle."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("getpass.getpass", lambda _prompt: "password")
    bundle = tmp_path / "dist" / "my_app"
    bundle.mkdir(parents=True)
    (bundle / "my_app.py").write_text("print('my_app')\n", encoding="utf-8")
    return tmp_path


@pytest.fixture
def repository(folder):
    """Create the default repository of the first example."""
    run(render("create")[0])
    return folder


# ///////////////////////////////////////////////////////////////
# TESTS - generated fragments
# ///////////////////////////////////////////////////////////////


def test_should_match_the_committed_fragments_when_regenerated():
    # The demo shows the version it was recorded with: a release that changes
    # nothing else must not require a new recording.
    version = re.compile(r"eztuf \d+\.\d+\.\S+\n")
    for path, expected in WIDGETS["render_all"]().items():
        committed = path.read_text(encoding="utf-8")
        assert version.sub("", committed) == version.sub("", expected), (
            f"{path.name} is out of date: run `uv run poe docs-widgets`"
        )


# ///////////////////////////////////////////////////////////////
# TESTS - repository examples
# ///////////////////////////////////////////////////////////////


@pytest.mark.parametrize(
    "answers",
    [
        {},
        {
            "app_version_attr": "my_app.__version__",
            "repo_dir": "updates",
            "keys_dir": "keys",
            "keys_root": ["root", "root_two"],
            "threshold_root": 2,
            "encrypt_root": True,
            "days_timestamp": 3,
        },
        {"keys_snapshot": ["online"], "keys_timestamp": ["online"]},
    ],
)
def test_should_save_the_displayed_config_when_creating_a_repository(folder, answers):
    script, config = render("create", **answers)

    run(script)

    saved = folder / Repository.config_filename
    assert json.loads(config) == json.loads(saved.read_text(encoding="utf-8"))
    # The displayed file itself must load too.
    saved.write_text(config, encoding="utf-8")
    repo = Repository.from_config()
    assert (repo.metadata_dir / "1.root.json").exists()
    for name in {key for keys in repo.key_map.values() for key in keys}:
        private_key = (repo.keys_dir / name).read_bytes()
        assert (b"ENCRYPTED" in private_key) == (name in repo.encrypted_keys)


@pytest.mark.parametrize(
    ("answers", "flag", "expected"),
    [
        ({}, "shared_key", False),
        ({"keys_snapshot": ["timestamp"]}, "shared_key", True),
        ({}, "unreachable", False),
        ({"threshold_root": 2}, "unreachable", True),
        ({"threshold_root": 2, "keys_root": ["a", "b"]}, "unreachable", False),
    ],
)
def test_should_flag_weak_settings_when_configuring_roles(answers, flag, expected):
    assert WIDGETS["example_values"](TASKS["create"], answers)[flag] is expected


@pytest.mark.parametrize("use_command", [False, True])
@pytest.mark.parametrize(
    "answers", [{}, {"required": True}, {"skip_patch": True}, {"locked": True}]
)
@pytest.mark.usefixtures("repository")
def test_should_publish_the_release_when_running_the_example(use_command, answers):
    run_command("eztuf targets add 1.0.0 dist/my_app keystore")
    script, command = render("publish", **answers)

    run_command(command) if use_command else run(script)

    targets = read_metadata("targets")["targets"]
    archive = targets["my_app-1.1.0.tar.gz"]["custom"]["tufup"]
    assert archive["required"] is answers.get("required", False)
    assert ("my_app-1.1.0.patch" in targets) is not answers.get("skip_patch", False)


@pytest.mark.parametrize("use_command", [False, True])
@pytest.mark.parametrize("encrypted", [False, True])
@pytest.mark.usefixtures("repository")
def test_should_replace_the_key_when_running_the_example(use_command, encrypted):
    script, command = render("rotate", encrypted=encrypted)

    run_command(command) if use_command else run(script)

    repo = Repository.from_config()
    assert repo.key_map["root"] == ["root_two"]
    assert repo.encrypted_keys == (["root_two"] if encrypted else [])
    assert read_metadata("root")["version"] == 2


@pytest.mark.parametrize("use_command", [False, True])
@pytest.mark.parametrize("role", ["root", "targets", "snapshot", "timestamp"])
@pytest.mark.usefixtures("repository")
def test_should_renew_the_role_when_running_the_refresh_example(use_command, role):
    before = read_metadata(role)
    script, command = render("refresh", role=role, **{f"days_{role}": 500})

    run_command(command) if use_command else run(script)

    after = read_metadata(role)
    assert after["version"] == before["version"] + 1
    assert after["expires"] > before["expires"]


# ///////////////////////////////////////////////////////////////
# TESTS - client example
# ///////////////////////////////////////////////////////////////


@pytest.fixture
def application(tmp_path, monkeypatch):
    """Install example_app 1.0 and serve the test repository from disk."""
    install_dir = tmp_path / "installed"
    install_dir.mkdir()
    shutil.copy(TEST_REPO_DIR / "metadata" / "1.root.json", install_dir)
    monkeypatch.setattr(pathlib.Path, "home", lambda: tmp_path / "home")
    monkeypatch.setattr("builtins.input", lambda _prompt: "")

    def fetch(_self, url):
        path = TEST_REPO_DIR / url.removeprefix("https://example.com/")
        if not path.exists():
            from tuf.api.exceptions import DownloadHTTPError

            raise DownloadHTTPError("not found", 404)
        yield path.read_bytes()

    monkeypatch.setattr(AuthUrllib3Fetcher, "_fetch", fetch)
    return install_dir


@pytest.mark.parametrize("skip_confirmation", [False, True])
def test_should_install_the_update_when_running_the_custom_example(
    application, skip_confirmation
):
    (script,) = render(
        "update",
        app_name="example_app",
        version="1.0",
        installer="custom",
        skip_confirmation=skip_confirmation,
    )

    run(script, application / "update.py")

    assert len(list(application.iterdir())) > 1


@pytest.mark.parametrize(
    ("answers", "installer", "options"),
    [
        ({}, "install_update", {}),
        ({"installer": "gui"}, "install_gui_update", {"theme": "system"}),
        (
            {"installer": "gui", "theme": "dark", "accent": "#112233"},
            "install_gui_update",
            {"theme": "dark", "accent": "#112233"},
        ),
        (
            {
                "installer": "gui",
                "language": "fr",
                "buttons": "pill",
                "background": "ripple",
                "layout": "compact",
            },
            "install_gui_update",
            {
                "language": "fr",
                "buttons": "pill",
                "background": "ripple",
                "layout": "compact",
            },
        ),
    ],
)
def test_should_call_the_chosen_installer_when_running_the_client_example(
    application, monkeypatch, answers, installer, options
):
    install = Mock()
    monkeypatch.setattr(f"eztuf.client.{installer}", install)
    (script,) = render("update", app_name="example_app", version="1.0", **answers)

    run(script, application / "update.py")

    install.assert_called_once()
    assert options.items() <= install.call_args.kwargs.items()


@pytest.mark.parametrize("pre", [None, "rc", "b", "a"])
def test_should_check_the_chosen_channel_when_running_the_client_example(
    application, monkeypatch, pre
):
    check = Mock(return_value=None)
    monkeypatch.setattr(Client, "check_for_updates", check)

    run(render("update", pre=pre)[0], application / "update.py")

    check.assert_called_once_with(**({"pre": pre} if pre else {}))


# ///////////////////////////////////////////////////////////////
# TESTS - escaping and browser parity
# ///////////////////////////////////////////////////////////////


def test_should_keep_the_exact_value_when_it_contains_special_characters():
    script, command = render("publish", bundle_dir=HOSTILE)

    strings = [
        node.value
        for node in ast.walk(ast.parse(script))
        if isinstance(node, ast.Constant)
    ]
    assert HOSTILE in strings
    assert HOSTILE in shlex.split(command)


@pytest.mark.skipif(shutil.which("node") is None, reason="requires Node.js")
def test_should_render_the_same_files_when_using_the_browser_script():
    samples = {
        "text": ["", "other", HOSTILE],
        "list": [[], ["one"], ["one", HOSTILE]],
        "number": ["", 3],
        "switch": [True, False],
        "color": ["#112233"],
    }
    cases = [
        (task, answers)
        for task in TASKS.values()
        for answers in [
            {},
            *(
                {field["name"]: value}
                for field in task["fields"]
                for value in samples.get(field["kind"])
                or [choice["value"] for choice in field["choices"]]
            ),
            {
                field["name"]: True
                for field in task["fields"]
                if field["kind"] == "switch"
            },
        ]
    ]
    script = ROOT / "docs/javascripts/example-generator.js"
    harness = """
        const { readFileSync } = require("node:fs");
        const { runInThisContext } = require("node:vm");
        globalThis.document$ = { subscribe() {} };
        runInThisContext(readFileSync(process.argv[1], "utf8"));
        const cases = JSON.parse(readFileSync(0, "utf8"));
        const rendered = cases.map(([task, answers]) => renderFiles(task, answers));
        process.stdout.write(JSON.stringify(rendered));
    """

    result = subprocess.run(
        ["node", "-e", harness, str(script)],  # noqa: S607
        input=json.dumps(cases),
        capture_output=True,
        encoding="utf-8",
        check=True,
    )

    expected = [WIDGETS["render_files"](task, answers) for task, answers in cases]
    assert json.loads(result.stdout) == expected
