#!/bin/sh
# Run the curator with Claude Code in headless mode, for a scheduler (or by hand):
#   run.sh daily     read what happened since the last run; skipped when there is nothing to read
#   run.sh weekly    clean up and write the week's summary
# The report goes to .work/report-daily.md or .work/report-weekly.md, and a notification says so.
# Anything not in ALLOWED is refused, since nobody is there to approve it. A source read with a
# connector (mail, chat, calendar) needs its tool names added there, the reading ones only.
set -u
PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"; export PATH
M=$(cd "$(dirname "$0")/.." && pwd)
ALLOWED="Read,Edit,Write,Grep,Glob,Bash(git status *),Bash(git log *),Bash(git diff *),Bash(git add *),Bash(git commit *),Bash(python3 tools/*),Bash(python3 .work/draft/tools/*),Bash(sh tools/*),Bash(grep *),Bash(ls *),Bash(cat *),Bash(cd *)"

tell() { # a desktop notification on a Mac; elsewhere the report file is all there is
  command -v osascript >/dev/null 2>&1 && osascript -e "display notification \"$1\" with title \"Agent memory\"" >/dev/null 2>&1
  echo "$1"
}

cd "$M" && mkdir -p .work || exit 1
case "${1:-}" in
daily)
  sh tools/precheck.sh || exit 0
  PROMPT="[memory-curator] Daily run. Read $M/curator/role.md, then $M/curator/daily.md, and follow it exactly." ;;
weekly)
  PROMPT="[memory-curator] Weekly run. Read $M/curator/role.md, then $M/curator/weekly.md, and follow Part 1 exactly." ;;
*) sed -n '2,8p' "$0" >&2; exit 2 ;;
esac

REPORT=".work/report-$1.md"
if claude -p "$PROMPT" --permission-mode acceptEdits --allowedTools "$ALLOWED" >"$REPORT.new" 2>.work/run.log; then
  mv "$REPORT.new" "$REPORT"
  if [ "$1" = weekly ] || grep -q "Needs your answer" "$REPORT"; then tell "The $1 report is ready: $M/$REPORT"; fi
else
  tell "The $1 memory run failed: see $M/.work/run.log and $M/$REPORT.new"
  exit 1
fi
