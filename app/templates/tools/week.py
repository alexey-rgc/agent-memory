#!/usr/bin/env python3
"""The weekly summary: what changed since the last one, the questions still open, and recording
that it was shown. The weekly run starts on its own schedule (Sunday 20:00); `due` is the safety
net a daily run uses when that run never happened.

  week.py due             print "due" (exit 0) when the last summary is more than OVERDUE old,
                          which means a whole weekly run was missed; else "not due" (exit 1)
  week.py changes         print the commits and the files changed since the last summary; write
                          the full text of those changes to .work/week.diff
  week.py mark            record that the summary was shown: the next one starts from here
  week.py base            print the commit the last shown summary started from (to undo an item)
  week.py ask "<question>" "<context>"
                          keep a question for the owner; it is shown in every summary until
                          answered. The question is one short line, answerable at a glance;
                          the context holds the owner's words, quoted and dated, and the choices
  week.py open            print the questions still open
  week.py answered Q3 "<the answer>"   close a question the owner has answered
"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys

MEMORY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(MEMORY, ".work")
STATE = os.path.join(WORK, "state.json")
DIFF = os.path.join(WORK, "week.diff")
NOTES = os.path.join(WORK, "week-notes.md")    # what the daily runs left for the summary
QUESTIONS = os.path.join(WORK, "questions.json")       # asked of the owner, open until answered
FIRST_WINDOW = "7 days ago"
OVERDUE = dt.timedelta(days=7, hours=12)       # a week, plus the time a late run may still start


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", MEMORY, *args], capture_output=True, text=True, check=True).stdout.strip()


def read_state() -> dict:
    try:
        with open(STATE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def write_state(state: dict) -> None:
    os.makedirs(WORK, exist_ok=True)
    with open(STATE, "w") as f:
        json.dump(state, f, indent=2)


def is_ancestor(commit: str) -> bool:
    return bool(commit) and subprocess.run(
        ["git", "-C", MEMORY, "merge-base", "--is-ancestor", commit, "HEAD"], capture_output=True).returncode == 0


def base_commit(state: dict) -> str:
    """Where this week's changes start: the last summary, else a week back, else the first commit."""
    commit = state.get("review_commit", "")
    if is_ancestor(commit):
        return commit
    return git("rev-list", "-1", f"--before={FIRST_WINDOW}", "HEAD") or git("rev-list", "--max-parents=0", "HEAD")


def due(state: dict) -> bool:
    try:
        shown = dt.datetime.fromisoformat(state["review_at"])
    except (KeyError, ValueError):
        return True
    return dt.datetime.now().astimezone() - shown > OVERDUE


def read_questions() -> dict:
    try:
        with open(QUESTIONS) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"next": 1, "open": [], "answered": []}


def write_questions(data: dict) -> None:
    os.makedirs(WORK, exist_ok=True)
    with open(QUESTIONS + ".tmp", "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(QUESTIONS + ".tmp", QUESTIONS)


def print_open(data: dict) -> None:
    if not data["open"]:
        print("no open questions")
    for q in data["open"]:
        print(f"{q['id']} (asked {q['asked']}): {q['text']}")
        if q.get("context"):
            print(f"    context: {q['context']}")


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    rest = sys.argv[2:]
    if (command in ("ask", "answered")) != bool(rest):
        sys.exit(__doc__)
    state = read_state()
    if command == "due":
        print("due" if due(state) else "not due")
        sys.exit(0 if due(state) else 1)
    elif command == "changes":
        base = base_commit(state)
        scope = ["--", ".", ":!INDEX.md"]
        os.makedirs(WORK, exist_ok=True)
        with open(DIFF, "w") as f:
            f.write(git("diff", base, "HEAD", *scope) + "\n")
        with open(DIFF) as f:
            lines = sum(1 for _ in f)
        print(f"base {base[:9]} ({git('show', '-s', '--format=%ad', '--date=short', base)})")
        print("--- commits since then, oldest first")
        print(git("log", "--reverse", "--date=short", "--format=%h %ad %s%n%b", f"{base}..HEAD") or "none")
        print("--- files (A added, M changed, D deleted)")
        print(git("diff", "--name-status", base, "HEAD", *scope) or "none")
        print(f"--- full text: {DIFF} ({lines} lines)")
        if os.path.exists(NOTES):
            print(f"--- notes the daily runs left: {NOTES}")
        print("--- questions still open (show every one of them, with its id)")
        print_open(read_questions())
    elif command == "mark":
        state["review_base"] = base_commit(state)
        state["review_commit"] = git("rev-parse", "HEAD")
        state["review_at"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        write_state(state)
        if os.path.exists(NOTES):
            os.replace(NOTES, os.path.join(WORK, "week-notes.shown.md"))
        print(f"summary recorded at {state['review_commit'][:9]}, {state['review_at']}")
    elif command == "ask":
        if len(rest) != 2:
            sys.exit('usage: week.py ask "<question, one short line>" "<context: what the owner said, the choices>"')
        text, context = (" ".join(part.split()) for part in rest)
        data = read_questions()
        if any(q["text"] == text for q in data["open"]):
            sys.exit("already open")
        q = {"id": f"Q{data['next']}", "asked": dt.date.today().isoformat(), "text": text, "context": context}
        data["open"].append(q)
        data["next"] += 1
        write_questions(data)
        print(f"{q['id']} kept: {text}")
    elif command == "open":
        print_open(read_questions())
    elif command == "answered":
        if len(rest) != 2:
            sys.exit('usage: week.py answered Q3 "<the answer>"')
        data = read_questions()
        hit = [q for q in data["open"] if q["id"].lower() == rest[0].lower()]
        if not hit:
            sys.exit(f"no open question {rest[0]}")
        data["open"].remove(hit[0])
        data["answered"].append({**hit[0], "answered": dt.date.today().isoformat(), "answer": rest[1]})
        write_questions(data)
        print(f"{hit[0]['id']} closed")
    elif command == "base":
        if not state.get("review_base"):
            sys.exit("no summary has been shown yet")
        print(state["review_base"])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
