"""Rank query hits and render numbered evidence from a single snapshot."""

import math
import re
from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from models import NAME, Keys, Note, Snapshot

STOP = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "can",
    "do",
    "does",
    "for",
    "from",
    "how",
    "i",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "the",
    "their",
    "this",
    "to",
    "was",
    "what",
    "when",
    "where",
    "which",
    "who",
    "with",
}


def words(text: str) -> list[str]:
    # A ticket-like identifier must match in full, never just its shared prefix.
    return re.findall(r"[^\W_]+-\d+\b|[^\W_]+", text.casefold())


def phrase(key: str, query: str) -> bool:
    parts = words(key)
    return bool(parts) and " " + " ".join(parts) + " " in query


def graph(notes: Mapping[str, Note]) -> dict[str, list[tuple[str, str]]]:
    links = defaultdict(list)
    for note in notes.values():
        for kind, target in note.edges:
            links[note.name].append((kind, target))
            if kind in ("applies-to", "supersedes"):
                links[target].append(("←" + kind, note.name))
    return links


def render(note: Note, links: list[tuple[str, str]], hits: list[int] | None, today: date) -> str:
    header = [note.name, note.path]
    if (today - note.verified).days > 45:
        header.append("STALE")
    if any(kind == "←supersedes" for kind, _ in links):
        header.append("SUPERSEDED")
    if hits is None:
        lines = range(len(note.lines))
        links = [(kind, name) for kind, name in links if kind.startswith("←")]
    else:
        header.extend(
            filter(None, (note.status, f"verified {note.verified}", f"source {note.source}"))
        )
        lines = [note.description, *hits]
    output = [" | ".join(header), *(f"{i + 1}: {note.lines[i]}" for i in lines)]
    if links:
        output.append("links " + ", ".join(f"{kind} {target}" for kind, target in links))
    return "\n".join(output)


INTENTS = {
    "org": {"who", "person", "people", "contact", "name", "owner"},
    "project": {"project", "projects", "status"},
    "preference": {"prefer", "preference", "preferences", "wants"},
    "decision": {"decision", "decisions", "ruling", "chose", "decided"},
    "lesson": {"lesson", "mistake", "trap"},
    "reference": {"system", "service", "domain", "host"},
    "github_repo": {"repo", "repos", "repository", "repositories"},
    "github_user": {"login", "username", "github"},
    "linear_ticket": {"linear", "ticket", "issue"},
    "slack_user": {"slack", "user"},
    "slack_handle": {"slack", "handle"},
    "slack_dm": {"dm", "message"},
}


def typed_bonus(note: Note, item: Keys, tokens: set[str], matched: list[str]) -> float:
    # Keep the generator's identifier namespaces. Blend in the note type,
    # project lifecycle and the target's role in a typed relationship.
    folder = note.path.split("/")[0]
    bonus = 0.6 if tokens & INTENTS[folder] else 0
    if note.status and note.status in tokens:
        bonus += 0.5
    if any(
        kind in ("people", "applies-to", "uses", "feeds") and set(words(target)) <= tokens
        for kind, target in note.edges
    ):
        bonus += 0.4
    kinds = item.identifiers
    if kinds.keys() - INTENTS.keys():
        raise ValueError("unknown identifier kind")
    if any(tokens & INTENTS[kind] for kind in kinds):
        bonus += 0.5
    if any(key in matched for values in kinds.values() for key in values):
        bonus += 1
    return bonus


@dataclass(frozen=True)
class Matches:
    terms: set[str]
    covered: set[str]
    fields: dict[str, dict[int, set[str]]]
    snippets: dict[str, list[int]]
    ranked: list[str]
    ambiguous: set[str]


def rank(snapshot: Snapshot, query: str, links: dict[str, list[tuple[str, str]]]) -> Matches:
    notes = snapshot.notes
    tokens = words(query)
    terms = set(tokens) - STOP
    if not terms:
        raise ValueError("use specific keywords")
    normalized = " " + " ".join(tokens) + " "
    # Rank rare words more highly, counting each query term at most once per field.
    fields = {
        n.name: {i: terms.intersection(words(n.lines[i])) for i in n.searchable}
        for n in notes.values()
    }
    seen = {
        name: set.union(*lines.values()) | terms.intersection(words(name))
        for name, lines in fields.items()
    }
    frequency = Counter(t for matches in seen.values() for t in matches)
    weights = {t: 1 + math.log((1 + len(notes)) / (1 + frequency[t])) for t in terms}
    identifiers = {t for t in terms if any(c.isdigit() for c in t) and any(c.isalpha() for c in t)}

    def weight(matches: set[str]) -> float:
        return math.fsum(weights[t] for t in sorted(matches))

    scores = {}
    snippets = {}
    owners = defaultdict(set)
    exact = set()
    covered = set(frequency)
    for name, note in notes.items():
        item = snapshot.keys[name]
        keys = [name, *item.aliases, *(v for values in item.identifiers.values() for v in values)]
        matched = [key for key in keys if phrase(key, normalized)]
        if matched:
            exact.add(name)
            for key in matched:
                owners[tuple(words(key))].add(name)
                covered.update(words(key))
        field = fields[name]
        score = (
            weight(seen[name])
            + weight(field[note.description])
            + weight(terms.intersection(words(name)))
        )
        if identifiers.intersection(seen[name]):
            score += 2 * weight(terms)
        scores[name] = score + (3 * weight(terms) if matched else 0)
        if scores[name]:
            scores[name] += weight(terms) * typed_bonus(note, item, set(tokens), matched)
        bullets = [i for i in range(note.body, len(note.lines)) if field[i]]
        bullets.sort(key=lambda i: (not identifiers.intersection(field[i]), -weight(field[i])))
        snippets[name] = bullets

    expand(links, scores, exact, {name: weight(matches) for name, matches in seen.items()})
    ranked = sorted((k for k in scores if scores[k]), key=lambda k: (-scores[k], k))
    ambiguous = {k for group in owners.values() if len(group) > 1 for k in group}
    if not exact and ranked:
        tied = [name for name in ranked if scores[name] == scores[ranked[0]]]
        if len(tied) > 1:
            ambiguous.update(tied)
    return Matches(terms, covered, fields, snippets, ranked, ambiguous)


def expand(
    links: dict[str, list[tuple[str, str]]],
    scores: dict[str, float],
    exact: set[str],
    weights: dict[str, float],
) -> None:
    if not any(scores.values()):
        return
    # Only direct candidates seed the graph. Never expand recursively through a hub.
    seeds = exact or {min(scores, key=lambda k: (-scores[k], k))}
    for name in sorted(seeds):
        for kind, target in links[name]:
            if scores[target]:
                scores[target] += 0.5 * weights[target]
            elif kind == "←supersedes":
                scores[target] = scores[name] + 1


def search(snapshot: Snapshot, query: str, today: date) -> str:
    notes = snapshot.notes
    links = graph(notes)
    hits = rank(snapshot, query, links)
    ranked, ambiguous = hits.ranked, hits.ambiguous
    if not ranked:
        return "no_match\nLimit: no keyword match in this snapshot. Absence is inconclusive."
    terms, covered = hits.terms, hits.covered
    fields, snippets = hits.fields, hits.snippets
    status = "matches"
    if ambiguous:
        status = "ambiguous candidates " + ", ".join(sorted(ambiguous)[:8])
    if terms - covered:
        status += " | unmatched " + " ".join(sorted(terms - covered))
    count, lines = 3, 2
    if len(ranked) > count:
        status += f" | showing {count} of {len(ranked)}"

    displayed = {
        k: set.union(fields[k][notes[k].description], *(fields[k][i] for i in snippets[k][:lines]))
        for k in ranked
    }
    chosen = ranked[:count]
    gaps = terms - set.union(*(displayed[k] for k in chosen))
    flags = ["Keyword hits alone cannot establish a claim or relationship."]
    if gaps:
        flags.append(
            "Absent from displayed descriptions and bullets: " + ", ".join(sorted(gaps)) + "."
        )
    elif all(terms - displayed[k] for k in chosen):
        flags.append("The terms occur across different notes. Check for a source linking them.")
    if ambiguous:
        flags.append("Multiple candidates. Verify identity before attribution.")
    if any(
        (today - notes[k].verified).days > 45 or any(kind == "←supersedes" for kind, _ in links[k])
        for k in chosen
    ):
        flags.append("Stale or superseded evidence requires a current source.")
    if len(ranked) > count or any(len(snippets[k]) > lines for k in chosen):
        flags.append("Some matches omitted. Narrow the query or read ids.")
    status += "\nLimit: " + " ".join(flags)
    results = [render(notes[k], links[k], sorted(snippets[k][:lines]), today) for k in chosen]
    return "\n\n".join([status, *results])


def validate(args: dict) -> None:
    if not isinstance(args, dict) or set(args) not in ({"query"}, {"ids"}):
        raise ValueError("provide query or ids, exclusively")
    if "query" in args:
        if (
            not isinstance(args["query"], str)
            or not args["query"].strip()
            or len(args["query"]) > 512
        ):
            raise ValueError("expected 1–512 query characters")
    else:
        ids = args["ids"]
        if (
            not isinstance(ids, list)
            or not 1 <= len(ids) <= 5
            or not all(isinstance(i, str) and len(i) <= 160 and re.fullmatch(NAME, i) for i in ids)
        ):
            raise ValueError("expected 1–5 lowercase note IDs")


def answer(snapshot: Snapshot, args: dict, today: date) -> str:
    if "query" in args:
        body = search(snapshot, args["query"], today)
    else:
        notes = snapshot.notes
        links = graph(notes)
        body = "\n\n".join(
            render(notes[i], links[i], None, today) if i in notes else f"unknown_id {i}"
            for i in dict.fromkeys(args["ids"])
        )
    return f"memory@sha256:{snapshot.revision} as of {today}\n{body}"
