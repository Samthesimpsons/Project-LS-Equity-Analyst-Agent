"""Tests for the live report preview (scripts/dev_html.py)."""

import os

import dev_html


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
