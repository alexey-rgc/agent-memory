"""Derive ranking keys exclusively from the validated Markdown in memory."""

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from types import MappingProxyType

from models import Keys, Note

ALIAS = "aliases"
REPO = r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_][A-Za-z0-9_.-]*"
GITHUB_URL = (
    rf"https?://github\.com/(?!orgs/|topics/|settings/|users/)({REPO})(?<!\.)(?=[/#?\s)`<>.]|$)"
)
REPO_LABEL = rf"\b(?:GitHub|repo(?:sitory)?)\s*:?\s*`({REPO})`"
REPO_VIEW_SOURCE = rf"\bgh\s+repo\s+view\s+({REPO})(?=[/\s,;`]|$)"
REPO_API_SOURCE = rf"(?<![\w/])repos/({REPO})(?=[/\s,;`]|$)"
SLACK_USER = r"\bSlack(?:\s+(?:user(?:\s+id)?|id))?\s*:?\s*`([UW][A-Z0-9]{8,19})`"
SLACK_DM = r"\b(?:Slack\s+)?DM(?:\s+id|\s+is)?\s*:?\s*`(D[A-Z0-9]{8,19})`"
SLACK_HANDLE = r"\bSlack handle\s*:?\s*`(@[A-Za-z0-9][A-Za-z0-9_.-]*)`"
GITHUB_LOGIN = r"@?[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*"
GITHUB_USER = rf"(?<!no )\bGitHub\s+(?:login|user(?:name)?|handle)\s*:?\s*`({GITHUB_LOGIN})`"
GITHUB_USER_SHORT = rf"(?<!no )\bGitHub\s+`({GITHUB_LOGIN})`"
TICKET = r"[A-Z][A-Z0-9]+-[1-9][0-9]*"
TICKET_LABEL = rf"\b(?:Linear(?:\s+(?:issue|ticket))?|ticket)\s*:?\s*`?({TICKET})\b"
LINEAR_URL = rf"https?://linear\.app/[^/\s]+/issue/({TICKET})(?=[/#?\s)`<>.,;]|$)"
TICKET_TOKEN = rf"(?<![\w./-])({TICKET})(?![\w/-]|\.\w)"
LINEAR_TEAM = r"\bteam\s+(?:key\s+)?`?([A-Z][A-Z0-9]+)\b"
NAME = r"[^\W_][\w'’+-]*(?: [^\W_][\w'’+-]*)*"


def aliases(line: str, note: Note) -> list[str]:
    text = line.removeprefix("description:").removeprefix("- ").strip().strip('"')
    named = re.match(r"(?i)(?:also called|also known as|alias(?:es)?)\s*:?\s+([^.!?]+)", text)
    title = re.match(rf"^({NAME})\s+\(([^()]+)\):", text)
    names = []
    if named:
        names = re.split(r"[,;]", named[1])
    elif title and title[1].casefold().replace(" ", "-") == note.name:
        alternatives = re.sub(r"(?i)^also\s+", "", title[2])
        names = re.split(r"[,;]", alternatives)
        if alternatives == title[2]:
            names = [
                name for name in names if all(word[0].isupper() for word in name.strip().split())
            ]
    elif note.path.startswith("org/"):
        person = re.match(rf"^({NAME})[:,.]", text)
        if (
            person
            and person[1].casefold().startswith(note.name + " ")
            and all(word[0].isupper() for word in person[1].split())
        ):
            names = [person[1]]

    values = [name.strip().strip("`") for name in names]
    return [
        value
        for value in values
        if re.fullmatch(NAME, value) and value.casefold().replace(" ", "-") != note.name
    ]


def namespaces(notes: Iterable[Note]) -> tuple[set[str], set[str]]:
    repositories = set()
    ticket_prefixes = set()
    for note in notes:
        source = note.source
        repositories.update(value.casefold() for value in re.findall(REPO_VIEW_SOURCE, source))
        if re.search(r"\bgh\s+api\b", source):
            repositories.update(value.casefold() for value in re.findall(REPO_API_SOURCE, source))
        for i in note.searchable:
            line = note.lines[i]
            repositories.update(value.casefold() for value in re.findall(REPO_LABEL, line))
            repositories.update(value.casefold() for value in re.findall(GITHUB_URL, line))
            for pattern in (TICKET_LABEL, LINEAR_URL):
                ticket_prefixes.update(ticket.split("-")[0] for ticket in re.findall(pattern, line))
            if re.search(r"\bLinear\b", line):
                ticket_prefixes.update(re.findall(LINEAR_TEAM, line))

    return repositories, ticket_prefixes


def extract(notes: Mapping[str, Note]) -> Mapping[str, Keys]:
    repositories, ticket_prefixes = namespaces(notes.values())
    result = {}
    for note in notes.values():
        fields: dict[str, dict[str, str]] = defaultdict(dict)
        for i in note.searchable:
            line = note.lines[i]
            values = [(ALIAS, value) for value in aliases(line, note)]
            for kind, pattern in (
                ("slack_user", SLACK_USER),
                ("slack_dm", SLACK_DM),
                ("slack_handle", SLACK_HANDLE),
                ("github_user", GITHUB_USER),
                ("github_repo", GITHUB_URL),
                ("linear_ticket", LINEAR_URL),
            ):
                values.extend((kind, value) for value in re.findall(pattern, line))
            if note.path.startswith("org/") and re.search(SLACK_USER, line):
                values.extend(
                    ("github_user", value) for value in re.findall(GITHUB_USER_SHORT, line)
                )
            values.extend(
                ("github_repo", value)
                for value in re.findall(rf"`({REPO})`", line)
                if value.casefold() in repositories
            )
            prose = re.sub(r"\[\[[^\]]+\]\]|https?://[^\s)`]+", "", line)
            values.extend(
                ("linear_ticket", ticket)
                for ticket in re.findall(TICKET_TOKEN, prose)
                if ticket.split("-")[0] in ticket_prefixes
            )
            for kind, value in sorted(set(values)):
                fields[kind].setdefault(value.casefold(), value)
        result[note.name] = Keys(
            tuple(fields.pop(ALIAS, {}).values()),
            MappingProxyType({kind: tuple(values.values()) for kind, values in fields.items()}),
        )
    return MappingProxyType(result)
