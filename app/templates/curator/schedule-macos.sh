#!/bin/sh
# Schedule the curator on a Mac without Orca: two launchd agents that call curator/run.sh.
#   schedule-macos.sh            Monday to Friday 17:30 (daily), Sunday 20:00 (weekly), local time
#   schedule-macos.sh remove     take both away
# A run missed while the Mac slept starts when it wakes; one missed while it was off does not, and
# the next run reads from where the last one stopped.
set -eu
M=$(cd "$(dirname "$0")/.." && pwd)
DIR="$HOME/Library/LaunchAgents"
GUI="gui/$(id -u)"

slot() { printf '    <dict><key>Weekday</key><integer>%s</integer><key>Hour</key><integer>%s</integer><key>Minute</key><integer>%s</integer></dict>\n' "$1" "$2" "$3"; }
agent() { # kind, then the slots on standard input
  label="local.agent-memory.$1"; plist="$DIR/$label.plist"
  { cat <<X
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$label</string>
  <key>ProgramArguments</key>
  <array><string>/bin/sh</string><string>$M/curator/run.sh</string><string>$1</string></array>
  <key>StartCalendarInterval</key>
  <array>
X
    cat
    printf '  </array>\n</dict>\n</plist>\n'
  } > "$plist"
  launchctl bootout "$GUI/$label" 2>/dev/null || true
  launchctl bootstrap "$GUI" "$plist"
  echo "scheduled: $label"
}

if [ "${1:-}" = remove ]; then
  for kind in daily weekly; do
    launchctl bootout "$GUI/local.agent-memory.$kind" 2>/dev/null || true
    rm -f "$DIR/local.agent-memory.$kind.plist"
  done
  echo "removed"; exit 0
fi
mkdir -p "$DIR"
for day in 1 2 3 4 5; do slot "$day" 17 30; done | agent daily
slot 0 20 0 | agent weekly
