"""Serve a live preview of the report of the latest run folder.

Usage: poe dev-html [--run runs/<date>] [--port 8000]

Each page load reads the run files again and reloads src/lsea/report.py, so a browser refresh shows a code
change. The server binds 127.0.0.1 only. It never writes report.html or runs/journal.csv.
"""

import argparse
import html
import importlib
import re
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import lsea.report

RUNS = Path(__file__).resolve().parent.parent / "runs"
DATED = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _has_stocks(run: Path) -> bool:
    return any((d / "fundamentals.json").exists() or (d / lsea.report.REFUSED).exists() for d in run.iterdir())


def latest_run() -> Path:
    """The latest runs/<date>/ folder with at least one stock folder."""
    runs = sorted(d for d in RUNS.iterdir() if d.is_dir() and DATED.match(d.name) and _has_stocks(d))
    if not runs:
        raise SystemExit(f"No run folder with stock folders in {RUNS}.")
    return runs[-1]


def previous_run(run: Path) -> Path | None:
    """The latest earlier runs/<date>/ folder with a report.html, as in step 9 of /portfolio-review."""
    earlier = [d for d in RUNS.iterdir() if DATED.match(d.name) and d.name < run.name and (d / "report.html").exists()]
    return max(earlier, default=None)


def page(run: Path, previous: Path | None) -> str:
    report = importlib.reload(lsea.report)
    old = report.load_run(previous)[1] if previous else None
    snap, cards = report.load_run(run, previous=old)
    return report.render(run, snap, cards, report.changes(cards, old) if old is not None else None)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", type=Path, help="run folder (default: the latest runs/<date>/ with stocks)")
    parser.add_argument("--port", type=int, default=8000, help="port; a busy port falls back to a free one")
    args = parser.parse_args()
    run = args.run or latest_run()
    previous = previous_run(run)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path.split("?")[0] not in ("/", "/index.html"):
                self.send_error(404)
                return
            try:
                status, body = 200, page(run, previous)
            except Exception:
                status, body = 500, f"<pre>{html.escape(traceback.format_exc())}</pre>"
            data = body.encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, format: str, *args: object) -> None:
            pass

    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError:
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    print(f"Run {run}" + (f", changes since {previous.name}" if previous else ""))
    print(f"Preview: http://127.0.0.1:{server.server_port}/  (Ctrl+C stops it)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
