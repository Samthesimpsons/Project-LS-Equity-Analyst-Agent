"""PreToolUse hook for MCP calls: IBKR access is read-only. Exit code 2 blocks each IBKR tool outside READ_TOOLS."""

import json
import sys

READ_TOOLS = frozenset(
    f"mcp__ibkr__{name}"
    for name in (
        "authenticate",
        "complete_authentication",
        "get_account_balances",
        "get_account_positions",
        "get_account_summary",
        "get_account_trades",
        "get_alert",
        "get_alerts",
        "get_combo_identifier",
        "get_company_connections",
        "get_company_themes",
        "get_earnings_insight",
        "get_flow_type",
        "get_option_data",
        "get_option_parameters",
        "get_pa_allocation",
        "get_pa_performance_all_periods",
        "get_price_history",
        "get_price_snapshot",
        "get_saved_screener",
        "get_screener_asset_classes",
        "get_screener_capabilities",
        "get_screener_industries",
        "get_screener_templates",
        "get_screener_themes",
        "get_theme_details",
        "get_watchlist",
        "get_watchlists",
        "list_saved_screeners",
        "preview_screener",
        "run_saved_screener",
        "search_contracts",
        "search_earnings_insights",
        "search_futures",
        "search_investment_topics",
        "whats_new",
    )
)
IBKR_MARKS = ("ibkr", "interactive_brokers")


def blocked(tool: str) -> bool:
    name = tool.lower()
    return any(mark in name for mark in IBKR_MARKS) and tool not in READ_TOOLS


def main() -> int:
    try:
        tool = json.load(sys.stdin)["tool_name"]
    except Exception:
        print("ibkr_read_only: cannot read the hook input. The call is blocked.", file=sys.stderr)
        return 2
    if isinstance(tool, str) and not blocked(tool):
        return 0
    print(
        f"ibkr_read_only: {tool} is blocked. IBKR access is read-only: only the read tools of the "
        "project ibkr server can run (.claude/hooks/ibkr_read_only.py).",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
