#!/usr/bin/env bash
# The daily refresh as a Windows Task Scheduler task that starts WSL. It uses no agent and no Claude tokens.
#
#   bash scripts/refresh_task.sh install   # register the task: Tuesday to Saturday, 07:00 Windows time
#   bash scripts/refresh_task.sh status    # show the last run, the next run, and the result in the newest log
#   bash scripts/refresh_task.sh remove    # delete the task
#   bash scripts/refresh_task.sh run       # what the task runs: lsea refresh, output in runs/log/refresh/<date>.log
#
# A cron job in WSL stops with WSL. Task Scheduler starts WSL, wakes the PC, and runs a missed task.
# The US market closes at 04:00 or 05:00 Singapore time, so Tuesday to Saturday at 07:00 gets each close.
set -euo pipefail

TASK="lsea-refresh"
REPO="$(cd "$(dirname "$0")/.." && pwd)"

win() { powershell.exe -NoProfile -NonInteractive -Command - | tr -d '\r'; }

case "${1:-}" in
  run)
    cd "$REPO"
    uv="$(command -v uv || echo "$HOME/.local/bin/uv")"
    log="runs/log/refresh/$(date +%F).log"
    mkdir -p "$(dirname "$log")"
    status=0
    {
      echo "=== $(date '+%F %T %Z')"
      "$uv" run lsea refresh || status=$?
      echo "exit $status"
    } >> "$log" 2>&1
    exit "$status"
    ;;
  install)
    win <<EOF
\$action = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument '--headless wsl.exe -d $WSL_DISTRO_NAME -- bash "$REPO/scripts/refresh_task.sh" run'
\$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Tuesday,Wednesday,Thursday,Friday,Saturday -At '07:00'
\$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
Register-ScheduledTask -TaskName '$TASK' -Action \$action -Trigger \$trigger -Settings \$settings -Description 'lsea daily refresh in WSL: new prices and SEC data, no agent. See scripts/refresh_task.sh.' -Force | Out-Null
"Installed task $TASK."
EOF
    bash "$REPO/scripts/refresh_task.sh" status
    ;;
  status)
    win <<EOF
\$info = Get-ScheduledTaskInfo -TaskName '$TASK'
if (\$info.LastTaskResult -eq 267011) { "Last run:   never" } else { "Last run:   " + \$info.LastRunTime }
"Next run:   " + \$info.NextRunTime
EOF
    # Task Scheduler gets the exit code of conhost.exe, which is always 0. The log has the real result.
    log="$(ls "$REPO"/runs/log/refresh/*.log 2>/dev/null | tail -n 1)" || true
    if [ -z "$log" ]; then
      echo "Result:     no log in runs/log/refresh/"
    else
      awk -v f="${log#"$REPO"/}" '
        /^=== / { start = substr($0, 5); result = "no exit line (still running, or stopped)" }
        /^exit / { result = $0 }
        END { print "Result:     " result ", run of " start " (" f ")" }' "$log"
    fi
    ;;
  remove)
    win <<EOF
Unregister-ScheduledTask -TaskName '$TASK' -Confirm:\$false
"Removed task $TASK."
EOF
    ;;
  *)
    echo "usage: bash scripts/refresh_task.sh install|status|remove|run" >&2
    exit 2
    ;;
esac
