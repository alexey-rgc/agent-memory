#!/bin/sh
# The scheduler runs this before each daily run: exit 0 starts the run, any other exit skips it. It
# keeps the curator from starting, and spending a full read, on a day with nothing to read.
#   run when:  the store holds uncommitted writes, or the weekly summary is overdue,
#              or the owner worked with an agent since the last intake,
#              or the last intake is more than three days old (tools/collect.py --pending)
#   skip when: it is Saturday or Sunday (a run missed on Friday waits for Monday), or none of the above
# A skipped day loses nothing: the next run reads from the last intake, not from yesterday.
set -u
PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
M=$(cd "$(dirname "$0")/.." && pwd)

if [ "$(date +%u)" -ge 6 ]; then echo "skip: no daily run at the weekend"; exit 1; fi
if [ -n "$(git -C "$M" status --porcelain)" ]; then echo "run: the store holds uncommitted writes"; exit 0; fi
if python3 "$M/tools/week.py" due >/dev/null; then echo "run: the weekly summary is overdue"; exit 0; fi
python3 "$M/tools/collect.py" --pending
