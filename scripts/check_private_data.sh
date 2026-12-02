#!/bin/sh
# Block private portfolio data from commits. Repository visibility can change; git history keeps data.
# lefthook.yml runs it before each commit.

status=0

paths=$(git diff --cached --name-only --diff-filter=ACMR | grep -E '^runs/|(^|/)\.env|holdings[^/]*\.json$')
if [ -n "$paths" ]; then
  echo "pre-commit: private files are staged:" >&2
  echo "$paths" | sed 's/^/  /' >&2
  status=1
fi

# IBKR account IDs: "U" (live) or "DU" (paper), then 6 to 8 digits.
ids=$(git diff --cached -U0 --diff-filter=ACMR | grep -E '^\+' | grep -E '\bD?U[0-9]{6,8}\b')
if [ -n "$ids" ]; then
  echo "pre-commit: staged lines contain an IBKR account ID pattern:" >&2
  echo "$ids" | sed 's/^/  /' >&2
  status=1
fi

[ $status -eq 0 ] || echo "pre-commit: commit blocked. Unstage these changes and try again." >&2
exit $status
