"""Synthetic evidence checks, entirely in memory."""

import unittest
from datetime import date

from notes import build
from recall import answer, validate

TODAY = date(2026, 2, 15)


def note(name: str, body: str, folder: str = "org", extra: str = "") -> dict[str, bytes]:
    text = f"""---
name: {name}
type: {folder}
description: Sample
source: owner: log
verified: 2026-01-01
{extra}---
- {body}
"""
    return {f"{folder}/{name}.md": text.encode()}


class RecallTests(unittest.TestCase):
    def test_shared_alias_with_both_spellings_and_provenance(self) -> None:
        snapshot = build(
            note("zed", "Alias: North.") | note("beta", "Aliases: North, West."), "fixture"
        )
        found = answer(snapshot, {"query": "North"}, TODAY)
        self.assertIn("ambiguous candidates beta, zed", found)
        self.assertIn("Verify identity", found)
        self.assertIn("org/zed.md | verified 2026-01-01 | source owner: log", found)
        self.assertIn("8: - Alias: North.", found)
        self.assertNotIn("STALE", found)

    def test_typed_boost_without_new_evidence(self) -> None:
        files = note("abc", "Signal.") | note("zed", "Signal.", "project", "status: active\n")
        snapshot = build(files, "fixture")
        found = answer(snapshot, {"query": "signal active project"}, TODAY)
        self.assertLess(found.index("zed | project/"), found.index("abc | org/"))
        self.assertIn("unmatched active project", found)
        self.assertIn("Absent from displayed descriptions and bullets: active, project.", found)
        self.assertIn("no_match", answer(snapshot, {"query": "active project"}, TODAY))

    def test_identifier_namespace_and_misses(self) -> None:
        snapshot = build(
            note("abc", "Code ZX-42.") | note("zed", "Linear ticket ZX-42."), "fixture"
        )
        found = answer(snapshot, {"query": "ZX-42 linear"}, TODAY)
        self.assertIn("ambiguous candidates abc, zed", found)
        self.assertNotIn("linear_ticket", found)
        for term in ("ZX-43", "ZX 42"):
            self.assertIn("Absence is inconclusive.", answer(snapshot, {"query": term}, TODAY))

    def test_dispersed_terms_and_truncation(self) -> None:
        files = note("one", "Ocean.\n- Ocean.\n- Ocean.") | note("two", "Mountain.")
        self.assertIn(
            "across different notes",
            answer(build(files, "fixture"), {"query": "ocean mountain"}, TODAY),
        )
        files.update(note("three", "Ocean."))
        files.update(note("four", "Ocean."))
        found = answer(build(files, "fixture"), {"query": "ocean mountain"}, TODAY)
        self.assertIn("showing 3 of 4", found)
        self.assertIn("Some matches omitted", found)
        self.assertNotIn("10: - Ocean.", found)

    def test_supersession_and_full_reads(self) -> None:
        files = note("older", "Salt.", "decision") | note(
            "newer", "Fresh.", "decision", "supersedes: [older]\n"
        )
        snapshot = build(files, "fixture")
        found = answer(snapshot, {"query": "salt"}, TODAY)
        self.assertIn("newer | decision/", found)
        self.assertLess(found.index("newer |"), found.index("older |"))
        self.assertIn("Stale or superseded evidence", found)
        full = answer(snapshot, {"ids": ["older", "missing", "older"]}, TODAY)
        self.assertEqual(full.count("1: ---"), 1)
        self.assertIn("SUPERSEDED", full)
        self.assertIn("←supersedes newer", full)
        self.assertIn("unknown_id missing", full)

    def test_refuse_bad_arguments(self) -> None:
        for args in (
            {},
            {"query": ""},
            {"query": "  "},
            {"query": "x" * 513},
            {"query": "x", "ids": ["one"]},
            {"ids": []},
            {"ids": ["one"] * 6},
            {"ids": ["../one"]},
            {"ids": [1]},
            {"query": "x", "root": "/"},
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                validate(args)

    def test_refuse_invalid_notes(self) -> None:
        data = note("one", "test")["org/one.md"]
        for bad in (
            b"\xff",
            data + b"- sk-" + b"Z" * 24,
            data[4:],
            data.replace(b"one", b"two"),
            data.replace(b"org", b"project"),
            data.replace(b"2026-01-01", b"2026-02-30"),
            data.replace(b"source:", b"bad:"),
            data.replace(b"source:", b"source: a\nsource:"),
            data.replace(b"- test", b""),
            data + b"- [[absent]]\n",
            data.replace(b"source:", b"uses: [absent]\nsource:"),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                build({"org/one.md": bad}, "fixture")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            build(note("one", "Test.") | note("one", "Test.", "lesson"), "fixture")
