"""Serve a live preview of the report on 127.0.0.1.

Usage: poe dev-html [--run runs/<date>] [--port 8000]

Without --run, the preview shows a mock run (scripts/mock_run.py): made-up stocks that show each action.
With --run, it shows that run folder, with the changes since the last earlier run that has a report.html.

Each page load renders the report in a new Python process, so it uses the current code. The open page reloads
by itself when a file in src/lsea/, scripts/, or tests/fixtures/ changes. The server never writes report.html or
runs/journal.csv.
"""

import argparse
import html
import re
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
WATCH = [ROOT / "src" / "lsea", ROOT / "scripts", ROOT / "tests" / "fixtures"]
DATED = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PORTS = 20  # a busy port moves to the next one, up to 20 ports
RELOAD = """<script>(() => {
  let seen = null;
  setInterval(async () => {
    try {
      const v = await (await fetch('/__version', { cache: 'no-store' })).text();
      if (seen !== null && v !== seen) location.reload();
      seen = v;
    } catch (_) { /* the server is down */ }
  }, 800);
})();</script>"""


def previous_run(run: Path) -> Path | None:
    """The latest earlier runs/<date>/ folder with a report.html, as in step 9 of /portfolio-review."""
    earlier = [d for d in run.parent.iterdir() if DATED.match(d.name) and d.name < run.name
               and (d / "report.html").exists()]
    return max(earlier, default=None)


def render(run: Path | None) -> str:
    """The report HTML. run None: the mock run."""
    from lsea import report

    with tempfile.TemporaryDirectory() as tmp:
        if run is None:
            sys.path.insert(0, str(ROOT / "scripts"))
            import mock_run

            run, previous = mock_run.build(Path(tmp))
        else:
            previous = previous_run(run)
        old = report.load_run(previous)[1] if previous else None
        snap, cards = report.load_run(run, previous=old)
        return report.render(run, snap, cards, report.changes(cards, old) if old is not None else None)


def version(run: Path | None) -> str:
    """A token that changes when a watched file or the run folder changes."""
    files = [f for d in [*WATCH, *([run] if run else [])] for f in d.rglob("*") if f.is_file()]
    return str(max((f.stat().st_mtime_ns for f in files), default=0))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", type=Path, help="a run folder (default: the mock run)")
    parser.add_argument("--port", type=int, default=8000, help="the first port to try")
    parser.add_argument("--render", action="store_true", help=argparse.SUPPRESS)  # internal: print the HTML
    args = parser.parse_args()
    run = args.run.resolve() if args.run else None
    if args.render:
        sys.stdout.write(render(run))
        return

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            path = self.path.split("?")[0]
            if path == "/__version":
                self.reply(200, "text/plain", version(run))
            elif path in ("/", "/index.html"):
                cmd = [sys.executable, __file__, "--render", *(["--run", str(run)] if run else [])]
                done = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
                if done.returncode == 0:
                    self.reply(200, "text/html", done.stdout.replace("</body>", RELOAD + "\n</body>"))
                else:
                    self.reply(500, "text/html", f"<pre>{html.escape(done.stderr)}</pre>{RELOAD}")
            else:
                self.send_error(404)

        def reply(self, status: int, kind: str, body: str) -> None:
            data = body.encode()
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, format: str, *args: object) -> None:
            pass

    for port in range(args.port, args.port + PORTS):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    else:
        raise SystemExit(f"Ports {args.port}-{args.port + PORTS - 1} are busy. Use --port.")
    print(f"Data: {run or 'mock run (scripts/mock_run.py)'}")
    print(f"Preview: http://127.0.0.1:{server.server_port}/  (Ctrl+C stops it)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
