#!/usr/bin/env python3
"""Measure whether agents use the store: which sessions opened INDEX.md, and which entries.
A Claude Code session that gets the index through the import in CLAUDE.md has no need to open it, so
for those the entries are the number that counts.

Reads the tool calls in Claude Code and Codex session transcripts (never their output, so a file
that merely appears in a listing does not count) and looks for the store's paths. A session counts
when it was active in the window; its whole transcript is read, since the index is opened at the start.
The curator's own runs are left out. Reads only, writes nothing.

  usage.py              the last 7 days
  usage.py --days 30    another window (transcripts older than about 30 days are gone)
  usage.py --line       one line, for the weekly summary
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import json
import os
import re

import collect

MEMORY = collect.MEMORY
TYPES = ("org", "project", "reference", "preference", "lesson", "decision")
ENTRY = re.compile(r"(?:^|[/\s\"'=])%s/((?:%s)/[a-z0-9-]+\.md|INDEX\.md|RULES\.md)"
                   % (re.escape(os.path.basename(MEMORY)), "|".join(TYPES)))
CURATOR = re.compile(r"^\s*\[memory-curator\]")
BOTS = os.path.join(collect.HOME, ".orca", "bots")


def claude_session(path: str):
    """cwd, the first thing said in the owner's seat, and the text of every tool call."""
    cwd, first, calls = "", "", []
    with open(path, errors="replace") as f:
        for line in f:
            if '"tool_use"' not in line and first and cwd:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("isSidechain"):
                continue
            cwd = cwd or d.get("cwd") or ""
            content = (d.get("message") or {}).get("content")
            if d.get("type") == "user" and not first and not d.get("isMeta"):
                text = collect.text_of(content, ("text",))
                if text.strip() and not collect.NOISE.match(text):
                    first = text
            if d.get("type") == "assistant" and isinstance(content, list):
                calls += [json.dumps(b.get("input")) for b in content
                          if isinstance(b, dict) and b.get("type") == "tool_use"]
    return cwd, first, calls


def codex_session(path: str):
    cwd, first, calls = "", "", []
    with open(path, errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            p = d.get("payload") or {}
            if d.get("type") == "session_meta":
                cwd = p.get("cwd") or cwd
            elif d.get("type") == "response_item":
                kind = p.get("type", "")
                if kind == "message" and p.get("role") == "user" and not first:
                    text = collect.text_of(p.get("content"), ("input_text", "text"))
                    if text.strip() and not collect.NOISE.match(text):
                        first = text
                elif kind.endswith("_call"):  # function_call, local_shell_call, custom_tool_call
                    calls.append(json.dumps({k: v for k, v in p.items() if k not in ("id", "call_id")}))
    return cwd, first, calls


def measure(days: int) -> dict:
    cutoff = (dt.datetime.now() - dt.timedelta(days=days)).timestamp()
    sources = [
        (os.path.join(collect.CLAUDE, "projects", "*", "*.jsonl"), claude_session),
        (os.path.join(collect.CODEX, "sessions", "*", "*", "*", "*.jsonl"), codex_session),
    ]
    sessions = []
    for pattern, reader in sources:
        for path in glob.glob(pattern):
            try:
                if os.path.getmtime(path) < cutoff:
                    continue
            except OSError:
                continue
            cwd, first, calls = reader(path)
            if not calls or cwd.startswith(BOTS) or CURATOR.match(first):
                continue  # no work done, or the curator itself
            opened = set()
            for call in calls:
                opened.update(ENTRY.findall(call.replace("\\\\", "/").replace("\\/", "/")))
            sessions.append({
                "folder": collect.project_of(cwd),
                "worker": bool(collect.MACHINE.match(first)),
                "opened": opened,
            })
    entries = sorted(
        os.path.relpath(p, MEMORY) for t in TYPES for p in glob.glob(os.path.join(MEMORY, t, "*.md")))
    return {"days": days, "sessions": sessions, "entries": entries}


def share(part: int, whole: int) -> str:
    return f"{part} of {whole}" + (f" ({round(100 * part / whole)}%)" if whole else "")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--line", action="store_true", help="one line, for the weekly summary")
    args = ap.parse_args()

    m = measure(args.days)
    all_s = m["sessions"]
    index = [s for s in all_s if "INDEX.md" in s["opened"]]
    counts = {e: sum(1 for s in all_s if e in s["opened"]) for e in m["entries"]}
    never = [e for e, c in counts.items() if not c]
    top = sorted(((c, e) for e, c in counts.items() if c), reverse=True)

    if args.line:
        most = ", ".join(f"{e.split('/')[1][:-3]} ({c})" for c, e in top[:3]) or "none"
        went_on = [s for s in all_s if s["opened"] - {"INDEX.md", "RULES.md"}]
        print(f"Use, {args.days} days: an entry was opened in {share(len(went_on), len(all_s))} sessions, "
              f"the index by hand in {len(index)}; "
              f"most opened: {most}; {len(never)} of {len(counts)} entries never opened.")
        return

    print(f"Store use, {args.days} days to {dt.date.today()} (sessions that made a tool call; the curator's own left out)")
    for label, group in (("all sessions", all_s),
                         ("started by the owner", [s for s in all_s if not s["worker"]]),
                         ("workers and tools", [s for s in all_s if s["worker"]])):
        opened_index = sum(1 for s in group if "INDEX.md" in s["opened"])
        went_on = sum(1 for s in group if s["opened"] - {"INDEX.md", "RULES.md"})
        print(f"  {label:<21} {len(group):>3}   opened the index: {share(opened_index, len(group))}"
              f"   opened an entry: {share(went_on, len(group))}")
    print("By folder (sessions, opened the index):")
    folders: dict[str, list] = {}
    for s in all_s:
        folders.setdefault(s["folder"], []).append(s)
    for folder, group in sorted(folders.items(), key=lambda kv: -len(kv[1])):
        print(f"  {folder:<28} {len(group):>3}  {sum(1 for s in group if 'INDEX.md' in s['opened']):>3}")
    print("Entries opened (sessions each):")
    for c, e in top:
        print(f"  {c:>3}  {e}")
    print(f"Never opened in the window: {len(never)} of {len(counts)}")
    for e in never:
        print(f"       {e}")


if __name__ == "__main__":
    main()
