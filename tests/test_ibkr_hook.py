"""Tests for the IBKR read-only hook (.claude/hooks/ibkr_read_only.py).

Each test runs the hook as Claude Code does: the tool call as JSON on stdin. Exit code 2 blocks the call.
No test calls IBKR.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "ibkr_read_only.py"
CONNECTOR = "mcp__claude_ai_Interactive_Brokers_IBKR__"


def run(stdin: str) -> int:
    return subprocess.run([sys.executable, str(HOOK)], input=stdin, capture_output=True, text=True).returncode


def call(tool: str) -> int:
    return run(json.dumps({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": {}}))


@pytest.mark.parametrize("tool", [
    "mcp__ibkr__get_account_summary", "mcp__ibkr__get_account_positions", "mcp__ibkr__get_price_snapshot",
    "mcp__ibkr__search_contracts", "mcp__ibkr__authenticate", "mcp__ibkr__complete_authentication",
])
def test_the_read_tools_of_the_project_server_run(tool):
    assert call(tool) == 0


@pytest.mark.parametrize("tool", [
    "mcp__ibkr__create_order_instruction", "mcp__ibkr__delete_order_instruction", "mcp__ibkr__create_alert",
    "mcp__ibkr__edit_watchlist", "mcp__ibkr__set_alert_status", "mcp__ibkr__provide_customer_feedback",
    "mcp__ibkr__place_order", "mcp__ibkr__transfer_funds",  # a tool that IBKR can add later
    "mcp__IBKR__get_account_summary", "mcp__ibkr_2__get_account_summary",  # another server with an IBKR name
])
def test_every_other_tool_of_an_ibkr_server_is_blocked(tool):
    assert call(tool) == 2


@pytest.mark.parametrize("tool", ["get_account_summary", "create_order_instruction", "get_account_orders", "whats_new"])
def test_every_tool_of_the_claude_ai_ibkr_connector_is_blocked(tool):
    # The connector signs in with full access, so also its read tools are blocked.
    assert call(CONNECTOR + tool) == 2


@pytest.mark.parametrize("tool", ["mcp__claude_ai_Google_Drive__search_files", "mcp__claude_ai_Claude_Docs__read"])
def test_other_mcp_tools_run(tool):
    assert call(tool) == 0


@pytest.mark.parametrize("stdin", ["", "not json", "{}", '{"tool_name": 7}'])
def test_input_that_the_hook_cannot_read_is_blocked(stdin):
    assert run(stdin) == 2
