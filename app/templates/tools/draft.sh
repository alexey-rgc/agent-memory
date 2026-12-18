#!/bin/sh
# How the curator changes the store: edits are made in a private copy, checked there, and only a
# copy that passes the linter is brought into the store, as one commit. A broken or half-made
# edit never reaches the files agents read.
#
#   draft.sh open <kind>         start a fresh copy of the store. Kinds, and the limits they set:
#                                  daily   the daily intake
#                                  weekly  the weekly clean-up
#                                  owner   changes the owner ordered: no limit on their number
#   draft.sh check               lint the copy, hold it to its kind's limits, print what would change
#   draft.sh apply "<subject>"   commit the copy and bring it into the store
#   draft.sh drop                nothing to write: throw the copy away
# `apply` and `drop` also record the last collection as read (tools/collect.py --mark) and push
# the store to its backup, when it has one (the remote `origin`).
# `check` lists every bullet the copy removes or rewords. `apply` keeps that list for the weekly
# summary, so the owner sees what the store said before.
set -eu

M=$(cd "$(dirname "$0")/.." && pwd)
case "$M" in
*/.work/*) echo "draft: run the store's own copy of this script, not the draft's" >&2; exit 2 ;;
esac
W="$M/.work"
D="$W/draft"          # the copy: a clone of the store
KIND="$W/draft.kind"  # daily, weekly or owner
NOTE="$W/draft.md"    # one line per change; becomes the commit body
DIFF="$W/draft.diff"  # the full text of every edit
GONE="$W/draft.gone"  # bullets the copy removes or rewords
NOTES="$W/week-notes.md"

need_draft() {
  [ -d "$D/.git" ] && [ -f "$KIND" ] || { echo "draft: none open; run 'draft.sh open <kind>'" >&2; exit 1; }
}
store_clean() {
  [ -z "$(git -C "$M" status --porcelain)" ] || {
    echo "draft: the store has uncommitted changes; settle them first (curator/daily.md, step 1)" >&2
    exit 1
  }
}
lint() { # holds the copy to its kind's limits; the owner's own orders have none
  kind=$(cat "$KIND")
  if [ "$kind" = owner ]; then python3 "$D/tools/lint.py" --write
  else python3 "$D/tools/lint.py" --write --cap "$kind"; fi
}
tidy() { rm -rf "$D" "$KIND" "$NOTE" "$DIFF" "$GONE" "$W/message.txt"; }
backup() { # never stops a run: the store is already written
  git -C "$M" remote get-url origin >/dev/null 2>&1 || return 0
  GIT_TERMINAL_PROMPT=0 git -C "$M" push -q origin HEAD 2>/dev/null ||
    echo "draft: the backup push failed; the store itself is written, and the next run pushes again"
}

case "${1:-}" in
open)
  case "${2:-}" in
  daily | weekly | owner) ;;
  *) echo "draft: open needs a kind: daily, weekly or owner" >&2; exit 2 ;;
  esac
  store_clean
  mkdir -p "$W"
  tidy
  git clone -q "$M" "$D"
  cp -R "$M/tools" "$D/tools"
  printf '%s\n' "$2" > "$KIND"
  echo "$D"
  ;;
check)
  need_draft
  lint
  git -C "$D" add -N .
  git -C "$D" diff HEAD -- . ':!INDEX.md' > "$DIFF"
  echo "--- files the copy changes (A added, M changed, D deleted)"
  git -C "$D" status --short -- . ':!INDEX.md'
  echo "--- full text: $DIFF ($(wc -l < "$DIFF" | tr -d ' ') lines)"
  python3 "$D/tools/lint.py" --reworded > "$GONE"
  if [ -s "$GONE" ]; then
    echo "--- bullets the copy removes or rewords. Each must be wrong, dead or moved to a file you"
    echo "    name; if one is here because you needed room, put it back and split the file (RULES.md)"
    cat "$GONE"
  fi
  ;;
apply)
  need_draft
  [ -n "${2:-}" ] || { echo "draft: apply needs a subject line" >&2; exit 2; }
  store_clean
  lint
  python3 "$D/tools/lint.py" --reworded > "$GONE"
  git -C "$D" add -A
  if git -C "$D" diff --cached --quiet; then
    echo "draft: nothing to write"
  else
    { printf '%s\n\n' "$2"; [ -s "$NOTE" ] && cat "$NOTE"; } > "$W/message.txt"
    git -C "$D" commit -q -F "$W/message.txt"
    if [ "$(git -C "$M" rev-parse HEAD)" != "$(git -C "$D" rev-parse HEAD~1)" ]; then
      # The store moved while the copy was open (a session's write): replay the copy on top of it.
      git -C "$D" pull -q --rebase "$M" HEAD || {
        git -C "$D" rebase --abort 2>/dev/null || true
        echo "draft: the store changed the same lines meanwhile; open a new copy" >&2
        exit 1
      }
      python3 "$D/tools/lint.py"
    fi
    git -C "$M" pull -q --ff-only "$D" HEAD
    git -C "$M" log --oneline -1
    if [ -s "$GONE" ] && [ "$(cat "$KIND")" != owner ]; then
      { printf '%s before "%s", the store said (removed or reworded by it):\n' "$(date +%F)" "$2"
        sed 's/^/  /' "$GONE"; } >> "$NOTES"
    fi
  fi
  python3 "$M/tools/collect.py" --mark
  tidy
  rm -f "$W/candidates.md"
  backup
  ;;
drop)
  tidy
  rm -f "$W/candidates.md"
  python3 "$M/tools/collect.py" --mark
  backup
  echo "draft: dropped; the store is unchanged"
  ;;
*)
  sed -n '2,16p' "$0" >&2
  exit 2
  ;;
esac
