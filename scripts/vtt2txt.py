"""Convert YouTube auto-caption VTT to deduplicated plain text with minute markers.

Usage:
    yt-dlp --skip-download --no-playlist --write-auto-subs --write-subs \
        --sub-langs en-orig --sub-format vtt -o "%(id)s.%(ext)s" <video-url>
    python3 scripts/vtt2txt.py <id>.en-orig.vtt <id>.txt
"""
import re
import sys

src, dst = sys.argv[1], sys.argv[2]
ts_re = re.compile(r"^(\d{2}):(\d{2}):(\d{2})\.\d{3} --> ")
tag_re = re.compile(r"<[^>]+>")

lines_out, last, cur_sec, last_marker = [], None, 0, -1
for raw in open(src, encoding="utf-8"):
    raw = raw.rstrip("\n")
    m = ts_re.match(raw)
    if m:
        h, mi, s = map(int, m.groups())
        cur_sec = h * 3600 + mi * 60 + s
        continue
    if not raw.strip() or raw.startswith(("WEBVTT", "Kind:", "Language:")) or "-->" in raw:
        continue
    text = tag_re.sub("", raw).strip()
    if not text or text == last:
        continue
    last = text
    minute = cur_sec // 60
    if minute != last_marker and minute % 2 == 0:
        lines_out.append(f"\n[{minute:02d}:00]")
        last_marker = minute
    lines_out.append(text)

with open(dst, "w", encoding="utf-8") as f:
    f.write(" ".join(lines_out).replace(" \n[", "\n\n[").strip() + "\n")
