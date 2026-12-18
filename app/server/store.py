"""Read a trusted local tree without following links or publishing partial refreshes."""

import hashlib
import os
import re
import stat
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from datetime import date
from pathlib import Path

from models import NAME, Snapshot
from notes import BUDGET, build
from recall import answer, validate

MAX_BYTES = 65536
CHANGED = "Memory changed during recall. Retry when edits finish."


@contextmanager
def directory(name: str, parent: int | None = None) -> Iterator[int]:
    fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


@contextmanager
def open_root(root: Path) -> Iterator[int]:
    if root.anchor != "/" or ".." in root.parts or root == Path("/"):
        raise ValueError("provide an absolute memory directory without traversal")
    with ExitStack() as stack:
        fd = stack.enter_context(directory("/"))
        for part in root.parts[1:]:
            fd = stack.enter_context(directory(part, fd))
        yield fd


def read_note(fd: int, name: str, path: str) -> bytes:
    before = os.stat(name, dir_fd=fd, follow_symlinks=False)
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise ValueError(f"{path}: expected regular file without links")
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(name, flags, dir_fd=fd), "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not os.path.samestat(before, opened) or before.st_ctime_ns != opened.st_ctime_ns:
            raise ValueError(CHANGED)
        data = stream.read(MAX_BYTES + 1)
        after = os.stat(name, dir_fd=fd, follow_symlinks=False)
    if not os.path.samestat(before, after) or before.st_ctime_ns != after.st_ctime_ns:
        raise ValueError(CHANGED)
    if len(data) > MAX_BYTES:
        raise ValueError(f"{path}: over {MAX_BYTES} bytes")
    if len(data) != before.st_size:
        raise ValueError(CHANGED)
    return data


def capture(root: Path, identity: os.stat_result) -> tuple[str, dict[str, bytes]]:
    files = {}
    digest = hashlib.sha256()
    with open_root(root) as base:
        if not os.path.samestat(identity, os.fstat(base)):
            raise ValueError("Memory root replaced. Verify configuration and restart.")
        for folder in sorted(BUDGET):
            with directory(folder, base) as fd:
                before = os.fstat(fd)
                for name in sorted(os.listdir(fd)):
                    if name.startswith(".") and not name.endswith(".md"):
                        continue
                    if not re.fullmatch(NAME + r"\.md", name) or len(name) > 163:
                        raise ValueError(f"{folder}: invalid note path")
                    path = folder + "/" + name
                    data = read_note(fd, name, path)
                    digest.update(path.encode() + b"\0" + hashlib.sha256(data).digest())
                    files[path] = data
                after = os.stat(folder, dir_fd=base, follow_symlinks=False)
                if not os.path.samestat(before, after) or before.st_ctime_ns != after.st_ctime_ns:
                    raise ValueError(CHANGED)
    return digest.hexdigest(), files


class Memory:
    """One sequential stdio connection owns the last successfully verified snapshot."""

    def __init__(self, root: Path):
        self.root = root
        with open_root(root) as fd:
            self.identity = os.fstat(fd)
        self.current: Snapshot | None = None
        self.query_revision: str | None = None

    def recall(self, args: dict) -> str:
        validate(args)
        today = date.today()
        revision, files = capture(self.root, self.identity)
        snapshot = self.current
        if snapshot is None or snapshot.revision != revision:
            if not files and snapshot is not None and snapshot.notes:
                raise ValueError("empty memory store")
            snapshot = build(files, revision)
        for note in snapshot.notes.values():
            if note.verified > today:
                raise ValueError(f"{note.path}: verified date in future")
        result = answer(snapshot, args, today)
        # Check warm reads too. Never combine keys, links or text from different scans.
        if capture(self.root, self.identity)[0] != revision:
            raise ValueError(CHANGED)
        self.current = snapshot
        if "query" in args:
            self.query_revision = revision
        elif self.query_revision and self.query_revision != revision:
            result += "\nLimit: Memory changed since the search. Repeat the query before combining evidence."
        return result
