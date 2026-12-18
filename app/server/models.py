"""Validated working tree data shared by extraction and retrieval."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

NAME = r"[a-z0-9]+(?:-[a-z0-9]+)*"


@dataclass(frozen=True)
class Note:
    name: str
    path: str
    lines: tuple[str, ...]
    description: int
    body: int
    source: str
    verified: date
    status: str
    edges: tuple[tuple[str, str], ...]

    @property
    def searchable(self) -> tuple[int, ...]:
        return (self.description, *range(self.body, len(self.lines)))


@dataclass(frozen=True)
class Keys:
    aliases: tuple[str, ...]
    identifiers: Mapping[str, tuple[str, ...]]


@dataclass(frozen=True)
class Snapshot:
    revision: str
    notes: Mapping[str, Note]
    keys: Mapping[str, Keys]
