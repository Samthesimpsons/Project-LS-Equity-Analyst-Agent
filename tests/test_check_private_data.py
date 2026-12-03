"""Tests for the pre-commit check scripts/check_private_data.sh in a scratch git repository."""

import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "scripts" / "check_private_data.sh"


def check(tmp_path: Path, files: dict[str, str], delete: tuple[str, ...] = ()) -> subprocess.CompletedProcess:
    """Stage files (path: text) in a new repository, stage the deletes, and run the check."""
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run([*git, "init", "-q"], cwd=tmp_path, check=True)
    if delete:
        for name in delete:
            (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / name).write_text("old\n")
        subprocess.run([*git, "add", "-f", *delete], cwd=tmp_path, check=True)
        subprocess.run([*git, "commit", "-q", "-m", "old"], cwd=tmp_path, check=True)
        subprocess.run([*git, "rm", "-q", *delete], cwd=tmp_path, check=True)
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    if files:
        subprocess.run([*git, "add", "-f", *files], cwd=tmp_path, check=True)
    return subprocess.run(["sh", str(SCRIPT)], cwd=tmp_path, capture_output=True, text=True, check=False)


@pytest.mark.parametrize(
    "name",
    ["runs/data/2026-11-29/holdings.json", ".env", "config/.env.local", "notes/holdings_2026.json"],
)
def test_a_private_file_blocks_the_commit(tmp_path, name):
    result = check(tmp_path, {name: "{}\n"})
    assert result.returncode == 1
    assert f"  {name}" in result.stderr and "commit blocked" in result.stderr


# Joined at run time: as one literal, the check blocks the commit of this file.
@pytest.mark.parametrize("account", ["U" + "1234567", "DU" + "123456"])
def test_an_ibkr_account_id_in_a_staged_line_blocks_the_commit(tmp_path, account):
    result = check(tmp_path, {"notes.md": f"Account {account} holds MA.\n"})
    assert result.returncode == 1
    assert "IBKR account ID pattern" in result.stderr and account in result.stderr


def test_other_files_and_the_delete_of_a_private_file_pass(tmp_path):
    files = {"src/report.py": "U12345 is too short, and XU1234567 is not an account ID.\n"}
    result = check(tmp_path, files, delete=(".env",))
    assert result.returncode == 0 and result.stderr == ""
