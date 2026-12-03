import subprocess
import sys
from pathlib import Path

import lsea

FIXTURES = Path(__file__).parent / "fixtures"


def test_package_imports():
    assert lsea.__doc__


def test_the_cli_module_runs_as_a_script_and_returns_its_exit_code(tmp_path):
    def run(path: Path) -> subprocess.CompletedProcess:
        cmd = [sys.executable, "-m", "lsea.cli", "validate", "inputs", str(path)]
        return subprocess.run(cmd, capture_output=True, text=True, check=False)

    ok = run(FIXTURES / "ma_inputs.json")
    assert ok.returncode == 0 and ok.stdout.startswith("OK:")
    (tmp_path / "bad.json").write_text("{}")
    bad = run(tmp_path / "bad.json")
    assert bad.returncode == 1 and bad.stderr.startswith("lsea validate:")
