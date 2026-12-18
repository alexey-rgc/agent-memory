"""Validate the parts of the memory note format used for recall."""

import re
from datetime import date
from types import MappingProxyType

from metadata import extract
from models import NAME, Note, Snapshot

BUDGET = {
    "decision": 100,
    "lesson": 100,
    "org": 60,
    "preference": 80,
    "project": 170,
    "reference": 120,
}
EDGES = ("part-of", "uses", "feeds", "people", "applies-to", "supersedes", "see")
REQUIRED = {"name", "type", "description", "source", "verified"}
STATUS = {"planned", "active", "paused", "done", "archived"}
# Mirror the curator's credential patterns for uncommitted content, including source lines.
SECRET = re.compile(
    r"(sk-[A-Za-z0-9_-]{20,}|sk_live_[A-Za-z0-9]{16,}|gh[pousr]_[A-Za-z0-9]{30,}"
    r"|github_pat_[A-Za-z0-9_]{30,}|xox[abprs]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}"
    r"|eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}"
    r"|sbp_[a-f0-9]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)"
)
LINK = re.compile(r"\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]")


def front_matter(lines: tuple[str, ...], path: str) -> tuple[dict[str, str], int, int]:
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise ValueError(f"{path}: invalid front matter")
    end = lines.index("---", 1)
    meta = {}
    description = 0
    for i in range(1, end):
        if not lines[i].strip():
            continue
        key, colon, value = lines[i].partition(":")
        if not colon or key not in REQUIRED.union(EDGES, {"status"}) or key in meta:
            raise ValueError(f"{path}:{i + 1}: invalid or duplicate field")
        if key == "description":
            description = i
        value = value.strip()
        if value.startswith(('"', "'")) and value.endswith(value[0]):
            value = value[1:-1].strip()
        if not value or (key not in EDGES and value.startswith("[") and value.endswith("]")):
            raise ValueError(f"{path}:{i + 1}: expected non-empty field")
        meta[key] = value
    if REQUIRED - meta.keys():
        raise ValueError(f"{path}: missing {', '.join(sorted(REQUIRED - meta.keys()))}")
    return meta, description, end + 1


def relationships(meta: dict[str, str], body: str, path: str) -> tuple[tuple[str, str], ...]:
    edges = []
    for kind in EDGES:
        if kind not in meta:
            continue
        raw = meta[kind]
        if not raw.startswith("[") or not raw.endswith("]"):
            raise ValueError(f"{path}: expected a list for {kind}")
        if raw[1:-1].strip():
            edges.extend((kind, target.strip()) for target in raw[1:-1].split(","))
    for line in body.splitlines():
        if "[[" in LINK.sub("", line):
            raise ValueError(f"{path}: malformed link")
        edges.extend(("link", match[1].strip()) for match in LINK.finditer(line))
    if any(not re.fullmatch(NAME, target) for _, target in edges):
        raise ValueError(f"{path}: invalid link target")
    return tuple(dict.fromkeys(edges))


def parse(path: str, data: bytes) -> Note:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path}: expected UTF-8") from exc
    if "\0" in text:
        raise ValueError(f"{path}: NUL character")
    if SECRET.search(text):
        raise ValueError(f"{path}: possible credential in note")
    lines = tuple(text.splitlines())
    meta, description, body = front_matter(lines, path)
    name, folder = meta["name"], meta["type"]
    if folder not in BUDGET or path != f"{folder}/{name}.md":
        raise ValueError(f"{path}: name or type disagrees with path")
    status = meta.get("status", "")
    if (folder == "project" and status not in STATUS) or (folder != "project" and status):
        raise ValueError(f"{path}: invalid project status")
    try:
        verified = date.fromisoformat(meta["verified"])
        if verified.isoformat() != meta["verified"]:
            raise ValueError
    except ValueError as exc:
        raise ValueError(f"{path}: expected verified YYYY-MM-DD") from exc
    content = "\n".join(lines[body:])
    if not content.strip() or any(
        line.strip()
        and (not line.startswith("- ") or not line[2:].strip() or len(line.split()) > 40)
        for line in lines[body:]
    ):
        raise ValueError(f"{path}: expected non-empty bullets of at most 40 words")
    if len(content.split()) > BUDGET[folder] or len(meta["description"]) > 140:
        raise ValueError(f"{path}: description or body over budget")
    return Note(
        name,
        path,
        lines,
        description,
        body,
        meta["source"],
        verified,
        status,
        relationships(meta, content, path),
    )


def build(files: dict[str, bytes], revision: str) -> Snapshot:
    notes = {}
    for path, data in files.items():
        note = parse(path, data)
        if note.name in notes:
            raise ValueError(f"{path}: duplicate note ID")
        notes[note.name] = note
    for note in notes.values():
        for _, target in note.edges:
            if target not in notes:
                raise ValueError(f"{note.path}: missing linked note {target}")
    return Snapshot(revision, MappingProxyType(notes), extract(notes))
