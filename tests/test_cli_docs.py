"""Versioned documentation command checks."""

import webbrowser

import pytest

from eztuf import __version__, main


@pytest.mark.parametrize("opened", [True, False])
def test_should_open_installed_version_docs_when_invoked(monkeypatch, capsys, opened):
    calls = []

    def open_browser(url, *, new):
        calls.append((url, new))
        return opened

    monkeypatch.setattr("eztuf.repo._cli.webbrowser.open", open_browser)
    main(["docs"])
    url = f"https://neuraaak.github.io/eztuf/{__version__}/"
    assert calls == [(url, 2)]
    output = capsys.readouterr().out.splitlines()
    assert output[-1] == (f"Opened documentation: {url}" if opened else url)


@pytest.mark.parametrize("error", [OSError, RuntimeError, webbrowser.Error])
def test_should_exit_with_error_when_docs_browser_fails(monkeypatch, capsys, error):
    def open_browser(*_args, **_kwargs):
        raise error("Browser unavailable")

    monkeypatch.setattr("eztuf.repo._cli.webbrowser.open", open_browser)
    with pytest.raises(SystemExit) as exc:
        main(["docs"])
    assert exc.value.code == 1
    assert "Error: Browser unavailable" in capsys.readouterr().err
