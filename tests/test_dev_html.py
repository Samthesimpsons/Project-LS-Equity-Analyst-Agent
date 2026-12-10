"""Tests for the live report preview (scripts/dev_html.py) and its mock run (scripts/mock_run.py)."""

import os
import re
import signal
import socket
import subprocess
import sys
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import dev_html
import mock_run
import pytest

from lsea.report import ACTION_ORDER, action, load_run, report_path

SCRIPT = Path(dev_html.__file__)


def test_the_version_changes_with_a_watched_file_but_not_with_a_bytecode_file(tmp_path, monkeypatch):
    """Regression: a render writes __pycache__ files, so each source edit reloaded the preview twice."""
    monkeypatch.setattr(dev_html, "WATCH", [tmp_path])
    source = tmp_path / "report.py"
    source.write_text("x = 1\n")
    os.utime(source, ns=(1_000, 1_000))
    before = dev_html.version(None)
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "report.cpython-313.pyc").write_bytes(b"bytecode")
    assert dev_html.version(None) == before
    os.utime(source, ns=(2_000, 2_000))
    assert dev_html.version(None) != before


def test_the_version_of_a_run_changes_with_a_file_of_the_run(tmp_path, monkeypatch):
    monkeypatch.setattr(dev_html, "WATCH", [])
    (tmp_path / "levels.json").write_text("{}")
    os.utime(tmp_path / "levels.json", ns=(1_000, 1_000))
    assert dev_html.version(tmp_path) == "1000"
    assert dev_html.version(None) == "0"


def test_the_mock_run_shows_each_action(tmp_path):
    run, previous = mock_run.build(tmp_path)
    old = load_run(previous)[1]
    _, cards = load_run(run, previous=old)
    labels = {c.ticker: action(c)[0] for c in cards}
    assert labels == {
        "HOLD": "HOLD",
        "VEXT": "EXIT",
        "BRKN": "EXIT",
        "MOAT": "EXIT",
        "ADDZ": "ADD",
        "TRDE": "STOP-MANAGED",
        "CYCL": "HOLD",
        "FALL": "STOP-MANAGED",
        "NOPE": "NOT ANALYZED",
        "ADDN": "ADD",
        "WAIT": "WAIT",
        "NEWF": "STOP-MANAGED",
    }
    assert set(labels.values()) == set(ACTION_ORDER)
    new = next(c for c in cards if c.ticker == "NEWF")
    assert new.fundamentals and new.fundamentals.flags[0].startswith("new listing")
    assert new.quality and new.quality.fy is None and new.problem == ""


MOAT_EXIT = 'data-ticker="MOAT" data-role="holding" data-action="EXIT"'  # the moat downgrade since the last run


def test_the_default_render_is_the_mock_run_with_the_moat_downgrade_of_the_last_run():
    page = dev_html.render(None)
    assert page.startswith("<!doctype html>") and MOAT_EXIT in page
    assert "What changed" not in page


def test_the_render_of_a_run_folder_compares_it_with_the_previous_run_that_has_a_report(tmp_path):
    old = mock_run.build_run(tmp_path, mock_run.LAST_RUN, mock_run.PREVIOUS)
    new = mock_run.build_run(tmp_path, mock_run.TODAY, mock_run.CURRENT)
    assert MOAT_EXIT not in dev_html.render(new)
    report_path(old).parent.mkdir(parents=True)
    report_path(old).write_text("<!doctype html>")
    assert MOAT_EXIT in dev_html.render(new)


def test_the_render_flag_prints_the_page(tmp_path, monkeypatch, capsys):
    run = mock_run.build_run(tmp_path, mock_run.TODAY, mock_run.CURRENT[:1])
    monkeypatch.setattr(sys, "argv", ["dev_html.py", "--render", "--run", str(run)])
    dev_html.main()
    page = capsys.readouterr().out
    assert page.startswith("<!doctype html>") and 'data-ticker="HOLD"' in page


@contextmanager
def listening(count: int) -> Iterator[int]:
    """Listen on count consecutive free ports on 127.0.0.1. Yield the first port."""
    for first in range(20_000, 60_000, 101):
        sockets = []
        try:
            for port in range(first, first + count):
                s = socket.socket()
                sockets.append(s)
                s.bind(("127.0.0.1", port))
                s.listen()
        except OSError:
            continue
        else:
            yield first
            return
        finally:
            for s in sockets:
                s.close()
    pytest.fail("no free ports")


@contextmanager
def server(*args: str) -> Iterator[str]:
    """Start the preview server with args. Yield its URL. Stop it with Ctrl+C (SIGINT), which must exit with 0."""
    proc = subprocess.Popen([sys.executable, str(SCRIPT), *args], stdout=subprocess.PIPE, text=True)
    assert proc.stdout is not None
    proc.stdout.readline()  # Data: ...
    match = re.search(r"http://127\.0\.0\.1:\d+/", proc.stdout.readline())
    assert match, "the server prints its URL"
    try:
        yield match[0]
    finally:
        proc.send_signal(signal.SIGINT)
        assert proc.wait(timeout=10) == 0


def get(url: str) -> tuple[int, str, str]:
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return r.status, r.headers["Content-Type"], r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.headers["Content-Type"], e.read().decode()


def test_the_server_takes_the_next_port_and_serves_the_page_the_version_and_404():
    with listening(1) as busy, server("--port", str(busy)) as url:
        assert url == f"http://127.0.0.1:{busy + 1}/"
        status, kind, page = get(url + "index.html?x=1")
        assert (status, kind) == (200, "text/html; charset=utf-8")
        assert page.endswith(dev_html.RELOAD + "\n</body>\n</html>\n")
        status, _, token = get(url + "__version")
        assert status == 200 and token.isdigit()
        assert get(url + "nope")[0] == 404


def test_the_server_shows_a_render_error_as_a_500_page(tmp_path):
    with server("--run", str(tmp_path)) as url:
        status, _, page = get(url)
    assert status == 500 and "is not a run folder" in page and dev_html.RELOAD in page


def test_busy_ports_stop_the_server_with_a_hint(monkeypatch):
    with listening(dev_html.PORTS) as first:
        monkeypatch.setattr(sys, "argv", ["dev_html.py", "--port", str(first)])
        with pytest.raises(SystemExit, match=f"Ports {first}-{first + dev_html.PORTS - 1} are busy. Use --port."):
            dev_html.main()
