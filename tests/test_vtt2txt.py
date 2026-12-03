"""Tests for scripts/vtt2txt.py: YouTube auto-caption VTT to plain text with a marker every 2 minutes."""

import runpy
import sys
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "scripts" / "vtt2txt.py"

VTT = """WEBVTT
Kind: captions
Language: en

00:00:01.000 --> 00:00:03.000 align:start position:0%
hello<00:00:01.500><c> world</c>

00:00:03.000 --> 00:00:05.000
hello world
next line
<c></c>

00:01:10.000 --> 00:01:12.000
minute one has no marker
00:01.000 --> 00:02.000

00:02:05.000 --> 00:02:07.000
two minutes in
"""


def test_captions_become_deduplicated_text_with_a_marker_every_2_minutes(tmp_path, monkeypatch):
    src, dst = tmp_path / "in.vtt", tmp_path / "out.txt"
    src.write_text(VTT, encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["vtt2txt.py", str(src), str(dst)])
    runpy.run_path(str(SCRIPT), run_name="__main__")
    assert dst.read_text(encoding="utf-8") == (
        "[00:00] hello world next line minute one has no marker\n\n[02:00] two minutes in\n"
    )
