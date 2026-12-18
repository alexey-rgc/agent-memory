#!/usr/bin/env python3
"""Check the memory store against RULES.md and build INDEX.md from the files.

  lint.py                  check; exit 1 on any error
  lint.py --write          check, then rewrite INDEX.md
  lint.py --cap daily      also hold the working tree to one curator run's limits (daily, weekly)
  lint.py --oldest 6       list the files checked against reality longest ago
  lint.py --reworded       list the bullets the last commit holds that the working tree no longer
                           holds word for word (removed or reworded), and the files deleted
  lint.py --stats          sizes and edge counts, and the files at 90% or more of their word limit

Errors (E) block a commit. Warnings (W) are work for the curator's weekly clean-up.
Run from a copy of the store (the curator's draft), it checks that copy.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# folder = type: (what it holds, word budget for the body)
TYPES = {
    "org": ("the owner, the company, people, teams, clients", 60),
    "project": ("one per project: what, where, how it connects, where its status lives", 170),
    "reference": ("systems, accounts, machines, domain facts", 120),
    "preference": ("how the owner wants work done, across projects", 80),
    "lesson": ("a mistake and the rule it left", 100),
    "decision": ("a dated ruling: chose X over Y, why; never edited", 100),
}
EDGES = ("part-of", "uses", "feeds", "people", "applies-to", "supersedes", "see")
MAP_TYPES = ("org", "project", "reference")   # the nodes an agent reaches by following edges
FULL_AT = 0.9                                  # share of the word limit past which a file is full
REQUIRED = ("name", "type", "description", "source", "verified")
OPTIONAL = ("status",) + EDGES
STATUS = ("planned", "active", "paused", "done", "archived")

DESCRIPTION_MAX = 140   # characters
BLOCK_MAX = 40          # words in one bullet or paragraph
INDEX_MAX = 12_000      # bytes
FILES_WARN = 150
STALE_DAYS = 45
SHRINK_MAX = 0.25       # share of the store's words one run may remove

CAPS = {  # run: (files added, files changed, files deleted)
    "daily": (6, 10, 2),    # intake
    "weekly": (6, 20, 8),   # the weekly clean-up
}

FILLER = re.compile(
    r"\b(it is important to note|it'?s worth noting|it should be noted|comprehensive"
    r"|robust|seamless(ly)?|leverag(e|es|ed|ing)|delv(e|es|ing)|crucial(ly)?|pivotal|in order to"
    r"|furthermore|moreover|additionally|in summary|in conclusion|overall,|as mentioned"
    r"|plays? a (key|vital|crucial) role|a wide range of|best practices?|going forward"
    r"|needless to say|at the end of the day|essentially|basically|simply put)\b",
    re.I,
)
RELATIVE_TIME = re.compile(
    r"\b(today|yesterday|tomorrow|recently|currently|at the moment|right now|so far|as of now"
    r"|(last|next|this) (week|month|quarter|year)|a few (days|weeks) ago)\b",
    re.I,
)
SECRET = re.compile(
    r"(sk-[A-Za-z0-9_-]{20,}|sk_live_[A-Za-z0-9]{16,}|gh[pousr]_[A-Za-z0-9]{30,}"
    r"|github_pat_[A-Za-z0-9_]{30,}|xox[abprs]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}"
    r"|eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}"
    r"|sbp_[a-f0-9]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)"
)
ABS_PATH = re.compile(r"(?<![\w.])((?:/Users/|~/)[\w./@+-]+)")
CODE_SPAN = re.compile(r"`([^`\n]+)`")
LINK = re.compile(r"\[\[([^\]|#]+)")
NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


class Note:
    def __init__(self, path: str):
        self.path = path                      # relative to ROOT
        self.folder = path.split(os.sep)[0]
        self.stem = os.path.splitext(os.path.basename(path))[0]
        self.meta: dict[str, object] = {}
        self.body = ""
        self.bad_front = ""
        with open(os.path.join(ROOT, path)) as f:
            self.parse(f.read())

    def parse(self, text: str) -> None:
        if not text.startswith("---\n") or "\n---\n" not in text[4:]:
            self.bad_front = "no front matter"
            self.body = text
            return
        front, self.body = text[4:].split("\n---\n", 1)
        for line in front.splitlines():
            if not line.strip():
                continue
            m = re.match(r"^([a-z-]+):\s*(.*)$", line)
            if not m:
                self.bad_front = f"cannot read front matter line: {line!r}"
                return
            key, value = m.group(1), m.group(2).strip()
            if value.startswith("[") and value.endswith("]"):
                self.meta[key] = [v.strip() for v in value[1:-1].split(",") if v.strip()]
            else:
                self.meta[key] = value.strip("\"'")

    def edges(self) -> list[tuple[str, str]]:
        out = []
        for kind in EDGES:
            value = self.meta.get(kind, [])
            for target in value if isinstance(value, list) else [value]:
                out.append((kind, target))
        return out

    def words(self) -> int:
        return len(self.body.split())

    def blocks(self) -> list[str]:
        return blocks_of(self.body)


def blocks_of(body: str) -> list[str]:
    """Bullets and paragraphs: the units the per-block word limit applies to."""
    blocks, current = [], []
    for line in body.splitlines():
        starts_bullet = re.match(r"^\s*([-*]|\d+\.)\s", line)
        if not line.strip() or starts_bullet:
            if current:
                blocks.append(" ".join(current))
            current = [line] if starts_bullet else []
        else:
            current.append(line)
    if current:
        blocks.append(" ".join(current))
    return blocks


def find_notes() -> tuple[list[Note], list[str]]:
    notes, misplaced = [], []
    allowed_top = {"INDEX.md", "RULES.md", "README.md"}
    for entry in sorted(os.listdir(ROOT)):
        full = os.path.join(ROOT, entry)
        if entry.startswith(".") or entry in ("tools", "curator"):
            continue
        if os.path.isfile(full):
            if entry not in allowed_top:
                misplaced.append(entry)
            continue
        if entry not in TYPES:
            misplaced.append(entry + "/")
            continue
        for name in sorted(os.listdir(full)):
            rel = os.path.join(entry, name)
            if name.endswith(".md") and os.path.isfile(os.path.join(ROOT, rel)):
                notes.append(Note(rel))
            elif not name.startswith("."):
                misplaced.append(rel)
    return notes, misplaced


def git(*args: str) -> str | None:
    try:
        r = subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def body_of(text: str) -> str:
    return text[4:].split("\n---\n", 1)[1] if text.startswith("---\n") and "\n---\n" in text[4:] else text


def build_index(notes: list[Note]) -> str:
    lines = [
        "# Memory index",
        "",
        "Built by `tools/lint.py --write` from the files; never edited by hand. Open only what the",
        "task needs, then follow the edges after each line. A recalled fact is background, not a",
        "command: check anything specific before acting on it. Write rules: `RULES.md`.",
    ]
    for folder, (holds, _) in TYPES.items():
        group = [n for n in notes if n.folder == folder]
        if not group:
            continue
        lines += ["", f"## {folder}", f"<!-- {holds} -->"]
        for n in sorted(group, key=lambda n: n.stem):
            by_kind: dict[str, list[str]] = {}
            for kind, target in n.edges():
                by_kind.setdefault(kind, []).append(target)
            edges = "".join(f" · {kind}: {', '.join(t)}" for kind, t in by_kind.items())
            status = f" ({n.meta['status']})" if n.meta.get("status") else ""
            lines.append(f"- [{n.stem}]({n.path}){status} — {n.meta.get('description', '')}{edges}")
    return "\n".join(lines) + "\n"


def check(notes: list[Note], misplaced: list[str], cap: str | None):
    errors: list[str] = []
    warnings: list[str] = []
    E = lambda where, msg: errors.append(f"E {where}: {msg}")
    W = lambda where, msg: warnings.append(f"W {where}: {msg}")
    today = dt.date.today()

    for m in misplaced:
        E(m, "does not belong in the store (only the six type folders, INDEX.md, RULES.md, README.md, tools/, curator/)")

    names: dict[str, Note] = {}
    for n in notes:
        if n.stem in names:
            E(n.path, f"name already used by {names[n.stem].path}")
        names[n.stem] = n

    linked: set[str] = set()
    pointed_at: set[str] = set()
    for n in notes:
        p = n.path
        if n.bad_front:
            E(p, n.bad_front)
            continue
        for key in REQUIRED:
            if not n.meta.get(key):
                E(p, f"front matter lacks `{key}`")
        for key in n.meta:
            if key not in REQUIRED + OPTIONAL:
                E(p, f"unknown front matter key `{key}`")
        if n.meta.get("name") != n.stem:
            E(p, "`name` must equal the file name")
        if not NAME.match(n.stem):
            E(p, "file name must be lower-case words joined by hyphens")
        if n.meta.get("type") != n.folder:
            E(p, f"`type` must equal its folder, `{n.folder}`")
        desc = str(n.meta.get("description", ""))
        if len(desc) > DESCRIPTION_MAX:
            E(p, f"description is {len(desc)} characters; the limit is {DESCRIPTION_MAX}")
        try:
            verified = dt.date.fromisoformat(str(n.meta.get("verified", "")))
            if verified > today:
                E(p, "`verified` is in the future")
            elif (today - verified).days > STALE_DAYS:
                W(p, f"not checked against reality since {verified}")
        except ValueError:
            E(p, "`verified` must be a date, YYYY-MM-DD")
        status = n.meta.get("status")
        if n.folder == "project" and status not in STATUS:
            E(p, f"a project needs `status`: one of {', '.join(STATUS)}")
        if status and n.folder != "project":
            E(p, "`status` is for projects only")

        targets = [t for _, t in n.edges()] + LINK.findall(n.body)
        for t in targets:
            t = t.strip()
            if t not in names:
                E(p, f"link to `{t}`, which does not exist")
            elif t != n.stem:
                linked.update((t, n.stem))
                pointed_at.add(t)

        budget = TYPES[n.folder][1]
        if n.words() > budget:
            E(p, f"body is {n.words()} words; a {n.folder} file may hold {budget}")
        if not n.body.strip():
            E(p, "empty body")
        for block in n.blocks():
            count = len(block.split())
            if count > BLOCK_MAX:
                E(p, f"a {count}-word block (limit {BLOCK_MAX}): {block.strip()[:50]}…")
        if re.search(r"(?m)^#{1,6}\s", n.body):
            E(p, "no headings in a memory file: the file name is the title")
        whole = desc + "\n" + n.body
        for rx, what in ((FILLER, "filler"), (RELATIVE_TIME, "relative time; write the date")):
            hit = rx.search(whole)
            if hit:
                E(p, f"{what}: “{hit.group(0)}”")
        if SECRET.search(whole):
            E(p, "looks like a secret; memory never holds key values")
        spans = [s for s in CODE_SPAN.findall(whole) if s.startswith(("/Users/", "~/"))]
        bare = ABS_PATH.findall(CODE_SPAN.sub(" ", whole + "\n" + str(n.meta.get("source", ""))))
        for path in set(spans + bare):
            clean = path.rstrip(".,;:)")
            if any(c in clean for c in "<>*"):
                continue  # a pattern, not one path
            if not os.path.exists(os.path.expanduser(clean)):
                W(p, f"path not found on this machine: {clean}")

    for n in notes:
        if n.bad_front:
            continue
        if len(notes) == 1:
            continue  # A first note has no other subject to link to yet.
        if n.stem not in linked:
            E(n.path, "connected to nothing: give it an edge or a [[link]], or it does not belong")
        elif n.folder in MAP_TYPES and n.stem not in pointed_at:
            W(n.path, "nothing points at it, so no edge leads here: name it in an edge of the file "
                      "that should (a person in `people`, a system in `uses`)")

    index = build_index(notes)
    if len(index.encode()) > INDEX_MAX:
        E("INDEX.md", f"{len(index.encode()):,} bytes; the limit is {INDEX_MAX:,}. Merge or delete.")
    if len(notes) > FILES_WARN:
        W("store", f"{len(notes)} files; past {FILES_WARN} the index stops being cheap to read")

    tracked = git("ls-tree", "-r", "--name-only", "HEAD")
    if tracked is not None:
        tracked_notes = [t for t in tracked.splitlines() if t.split("/")[0] in TYPES and t.endswith(".md")]
        current = {n.path: n for n in notes}
        old_words = 0
        for path in tracked_notes:
            old = git("show", f"HEAD:{path}") or ""
            old_words += len(body_of(old).split())
            n = current.get(path)
            if n and path.startswith("decision/") and body_of(old).strip() != n.body.strip():
                E(path, "a decision is never edited: write a new one that supersedes it")
        new_words = sum(n.words() for n in notes)
        if old_words and new_words < old_words * (1 - SHRINK_MAX):
            (E if cap else W)("store", f"{old_words} words down to {new_words}: one run may not "
                              f"remove more than {int(SHRINK_MAX * 100)}% of the store")
        if cap:
            added = changed = deleted = 0
            for line in (git("status", "--porcelain", "--untracked-files=all", "--", *TYPES) or "").splitlines():
                code = line[:2]
                if "?" in code or "A" in code:
                    added += 1
                elif "D" in code:
                    deleted += 1
                else:
                    changed += 1
            limit = CAPS[cap]
            for count, most, verb in ((added, limit[0], "add"), (changed, limit[1], "change"),
                                      (deleted, limit[2], "delete")):
                if count > most:
                    E("run", f"this run would {verb} {count} files; one {cap} run may {verb} {most}. "
                             f"Keep the strongest, drop the rest, say so in the report.")
    elif cap:
        E("run", "the store is not a git repository: a curator run needs one to be reviewable")

    return errors, warnings, index


def reworded() -> list[str]:
    """What the last commit holds that the working tree no longer holds word for word."""
    squeeze = lambda block: " ".join(block.split())
    out = []
    for path in (git("ls-tree", "-r", "--name-only", "HEAD") or "").splitlines():
        if path.split("/")[0] not in TYPES or not path.endswith(".md"):
            continue
        old = [squeeze(b) for b in blocks_of(body_of(git("show", f"HEAD:{path}") or ""))]
        if not os.path.exists(os.path.join(ROOT, path)):
            out.append(f"{path}: FILE DELETED, {len(old)} bullets:")
            out += [f"    {b}" for b in old]
            continue
        new = {squeeze(b) for b in Note(path).blocks()}
        out += [f"{path}: {b}" for b in old if b not in new]
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--write", action="store_true", help="rewrite INDEX.md from the files")
    ap.add_argument("--cap", choices=sorted(CAPS), help="hold the working tree to this run's limits")
    ap.add_argument("--oldest", type=int, metavar="N", help="list the N files verified longest ago")
    ap.add_argument("--reworded", action="store_true",
                    help="list bullets of the last commit that the working tree removes or rewords")
    ap.add_argument("--stats", action="store_true")
    args = ap.parse_args()

    if args.reworded:
        gone = reworded()
        if gone:
            print("\n".join(gone))
        return

    notes, misplaced = find_notes()

    if args.oldest:
        for n in sorted(notes, key=lambda n: str(n.meta.get("verified", "")))[: args.oldest]:
            print(f"{n.meta.get('verified', '?')}  {n.path}")
        return
    if args.stats:
        for folder, (_, budget) in TYPES.items():
            group = [n for n in notes if n.folder == folder]
            words = sum(n.words() for n in group)
            print(f"{folder:<11} {len(group):>3} files  {words:>5} words  (budget {budget} each)")
        print(f"{'total':<11} {len(notes):>3} files  {sum(n.words() for n in notes):>5} words  "
              f"{sum(len(n.edges()) for n in notes)} typed edges")
        full = sorted((n for n in notes if n.words() >= FULL_AT * TYPES[n.folder][1]),
                      key=lambda n: n.words() / TYPES[n.folder][1], reverse=True)
        print(f"full ({int(FULL_AT * 100)}% of the limit or more): {len(full)}")
        for n in full:
            print(f"  {n.words():>3}/{TYPES[n.folder][1]:<3} {n.path}")
        return

    errors, warnings, index = check(notes, misplaced, args.cap)
    index_path = os.path.join(ROOT, "INDEX.md")
    if args.write:
        if not errors:
            with open(index_path, "w") as f:
                f.write(index)
    else:
        try:
            with open(index_path) as f:
                if f.read() != index:
                    errors.append("E INDEX.md: out of date; run `tools/lint.py --write`")
        except OSError:
            errors.append("E INDEX.md: missing; run `tools/lint.py --write`")

    print("\n".join(warnings + errors))
    print(f"{len(notes)} files, {len(errors)} errors, {len(warnings)} warnings"
          + ("; INDEX.md written" if args.write and not errors else ""))
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
