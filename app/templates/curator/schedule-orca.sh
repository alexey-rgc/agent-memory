#!/bin/sh
# Schedule the curator in Orca, after its bot exists there. Run once:
#   schedule-orca.sh <timezone> [bot-name]        e.g. schedule-orca.sh Europe/London
# Both runs report in the bot's Home Chat, where the owner answers. A run missed while the machine
# was off still starts within 20 hours.
set -eu
[ -n "${1:-}" ] || { sed -n '2,5p' "$0" >&2; exit 2; }
ORCA="${ORCA_CLI_COMMAND:-orca}"
TZONE="$1"
BOT="${2:-memory-curator}"
M=$(cd "$(dirname "$0")/.." && pwd)

"$ORCA" automations create --bot "$BOT" --name "Memory: daily run" \
  --trigger "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;BYHOUR=17;BYMINUTE=30" --timezone "$TZONE" \
  --runs-in chat --results-to chat --missed-run-grace-minutes 1200 \
  --precheck "sh $M/tools/precheck.sh" --precheck-timeout 120 \
  --prompt "[memory-curator] Daily run. Read $M/curator/daily.md and follow it exactly."

"$ORCA" automations create --bot "$BOT" --name "Memory: weekly clean-up and summary" \
  --trigger "FREQ=WEEKLY;BYDAY=SU;BYHOUR=20;BYMINUTE=0" --timezone "$TZONE" \
  --runs-in chat --results-to chat --missed-run-grace-minutes 1200 \
  --prompt "[memory-curator] Weekly run. Read $M/curator/weekly.md and follow Part 1 exactly."

"$ORCA" automations list
