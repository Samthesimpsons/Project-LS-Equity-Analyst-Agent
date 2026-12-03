"""scripts/refresh_task.sh with a fake powershell.exe and a fake uv."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "scripts" / "refresh_task.sh"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A copy of the script in a scratch repo. bin/ holds the fakes."""
    (tmp_path / "scripts").mkdir()
    shutil.copy(SCRIPT, tmp_path / "scripts" / "refresh_task.sh")
    (tmp_path / "bin").mkdir()
    fake(
        tmp_path,
        "powershell.exe",
        'cat > /dev/null\necho "Last run:   12/03/2026 07:00:00"\necho "Next run:   12/04/2026 07:00:00"',
    )
    return tmp_path


def fake(repo: Path, name: str, body: str) -> None:
    path = repo / "bin" / name
    path.write_text(f"#!/usr/bin/env bash\n{body}\n")
    path.chmod(0o755)


def run(repo: Path, command: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PATH": f"{repo / 'bin'}:{os.environ['PATH']}"}
    script = str(repo / "scripts" / "refresh_task.sh")
    return subprocess.run(["bash", script, command], check=False, capture_output=True, text=True, env=env)


def write_log(repo: Path, name: str, text: str) -> None:
    log = repo / "runs" / "log" / "refresh" / name
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(text)


def test_status_shows_the_exit_code_of_the_last_run_in_the_newest_log(repo: Path) -> None:
    write_log(repo, "2026-12-02.log", "=== 2026-12-02 07:00:00 +08\nok\nexit 0\n")
    write_log(
        repo,
        "2026-12-03.log",
        "=== 2026-12-03 07:00:00 +08\nok\nexit 0\n=== 2026-12-03 09:00:00 +08\nlsea refresh: failed\nexit 1\n",
    )
    out = run(repo, "status")
    assert out.returncode == 0, out.stderr
    assert "Next run:   12/04/2026 07:00:00" in out.stdout
    result = next(line for line in out.stdout.splitlines() if line.startswith("Result:"))
    assert "exit 1" in result
    assert "2026-12-03 09:00:00 +08" in result
    assert "runs/log/refresh/2026-12-03.log" in result


def test_status_shows_a_run_without_an_exit_line(repo: Path) -> None:
    write_log(repo, "2026-12-03.log", "=== 2026-12-03 07:00:00 +08\nexit 0\n=== 2026-12-03 09:00:00 +08\n")
    result = next(line for line in run(repo, "status").stdout.splitlines() if line.startswith("Result:"))
    assert "no exit line" in result
    assert "exit 0" not in result
    assert "2026-12-03 09:00:00 +08" in result


def test_status_without_a_log(repo: Path) -> None:
    out = run(repo, "status")
    assert out.returncode == 0, out.stderr
    assert "Result:     no log in runs/log/refresh/" in out.stdout


@pytest.mark.parametrize("code", [0, 3])
def test_run_logs_the_refresh_output_and_returns_its_exit_code(repo: Path, code: int) -> None:
    fake(repo, "uv", f'echo "uv $*"\nexit {code}')
    out = run(repo, "run")
    assert out.returncode == code
    (log,) = (repo / "runs" / "log" / "refresh").iterdir()
    lines = log.read_text().splitlines()
    assert lines[0].startswith("=== ")
    assert lines[1:] == ["uv run lsea refresh", f"exit {code}"]


def test_an_unknown_command_prints_the_usage(repo: Path) -> None:
    out = run(repo, "nope")
    assert out.returncode == 2
    assert "usage:" in out.stderr
