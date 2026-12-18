"""Exercise filesystem races and real stdio against disposable local notes."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from models import Snapshot
from server import lookup
from store import Memory, build

SERVER = Path(__file__).resolve().parents[2] / "app" / "server" / "server.py"
TEXT = """---
name: one
type: org
description: Test note
source: example
verified: 2026-01-01
---
- Alias: North.
"""
QUERY = {"query": "North"}


class StoreTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "memory"
        for sub in ("org", "project", "decision", "lesson", "preference", "reference"):
            (self.root / sub).mkdir(parents=True)
        self.note = self.root / "org/one.md"
        self.note.write_text(TEXT)
        self.store = Memory(self.root)

    def test_content_refresh_and_date_rollover(self) -> None:
        with patch("store.date") as clock:
            clock.today.return_value = date(2026, 2, 15)
            initial = self.store.recall(QUERY)
            self.assertNotIn("STALE", initial)
            clock.today.return_value = date(2026, 2, 16)
            with patch("store.build", side_effect=AssertionError("unnecessary rebuild")):
                self.assertIn("STALE", self.store.recall(QUERY))
        original = self.note.stat()
        self.note.write_text(TEXT.replace("North", "South"))
        os.utime(self.note, ns=(original.st_atime_ns, original.st_mtime_ns))
        full = self.store.recall({"ids": ["one"]})
        self.assertIn("Memory changed since the search", full)
        self.assertIn("South", full)
        self.assertNotEqual(initial.split()[0], full.split()[0])
        self.assertIn("no_match", self.store.recall(QUERY))
        self.assertIn("matches", self.store.recall({"query": "South"}))

    def test_add_rename_delete(self) -> None:
        self.store.recall(QUERY)
        path = self.note.with_name("two.md")
        path.write_text(TEXT.replace("one", "two"))
        self.assertIn("ambiguous candidates one, two", self.store.recall(QUERY))
        path = path.rename(path.with_name("three.md"))
        path.write_text(TEXT.replace("one", "three"))
        self.assertIn("ambiguous candidates one, three", self.store.recall(QUERY))
        path.unlink()
        self.assertNotIn("ambiguous", self.store.recall(QUERY))

    def test_invalid_refresh_never_serves_stale_cache(self) -> None:
        self.store.recall(QUERY)
        for data in ("bad", TEXT.replace("2026", "9999"), TEXT + "x" * 65536):
            self.note.write_text(data)
            response = lookup(self.store, QUERY)["result"]
            self.assertTrue(response["isError"])
            self.assertNotIn("North", response["content"][0]["text"])
        self.note.write_text(TEXT + "- Added.\n")
        with patch("notes.extract", side_effect=RuntimeError("injected")):
            self.assertTrue(lookup(self.store, QUERY)["result"]["isError"])
        self.assertIn("Added.", self.store.recall({"ids": ["one"]}))
        self.note.unlink()
        with self.assertRaisesRegex(ValueError, "empty"):
            self.store.recall(QUERY)

    def test_concurrent_edit_during_generation(self) -> None:
        def race(files: dict[str, bytes], revision: str) -> Snapshot:
            result = build(files, revision)
            self.note.write_text(TEXT.replace("North", "South"))
            return result

        with patch("store.build", side_effect=race), self.assertRaisesRegex(ValueError, "changed"):
            self.store.recall(QUERY)
        self.assertIsNone(self.store.current)
        self.assertIn("no_match", self.store.recall(QUERY))

    def test_links_and_special_files(self) -> None:
        outside = self.note.rename(self.root.parent / "outside.md")
        self.note.symlink_to(outside)
        self.assertTrue(lookup(self.store, QUERY)["result"]["isError"])
        self.note.unlink()
        os.link(outside, self.note)
        self.assertTrue(lookup(self.store, QUERY)["result"]["isError"])
        self.note.unlink()
        os.mkfifo(self.note)
        self.assertTrue(lookup(self.store, QUERY)["result"]["isError"])
        self.note.unlink()
        outside.rename(self.note)
        moved = self.note.parent.rename(self.root.parent / "moved")
        self.note.parent.symlink_to(moved)
        self.assertTrue(lookup(self.store, QUERY)["result"]["isError"])

    def test_root_traversal_symlinks_and_replacement(self) -> None:
        alias = self.root.parent / "alias"
        alias.symlink_to(self.root.parent)
        for root in (Path("."), self.root / ".." / "memory", alias / "memory", alias):
            with self.subTest(root=root), self.assertRaises((ValueError, OSError)):
                Memory(root)
        self.root.rename(self.root.parent / "old")
        for folder in ("org", "project", "decision", "lesson", "preference", "reference"):
            (self.root / folder).mkdir(parents=True)
        self.note.write_text(TEXT)
        with self.assertRaisesRegex(ValueError, "replaced"):
            self.store.recall(QUERY)

    def test_stdio(self) -> None:
        def call(args: dict) -> dict:
            return {"name": "memory_recall", "arguments": args}

        requests = [
            ("initialize", {"protocolVersion": "2025-06-18"}),
            ("notifications/initialized", {}),
            ("tools/list", {}),
            ("tools/call", call(QUERY)),
            ("tools/call", call({"ids": ["one"]})),
            ("tools/call", call({"ids": ["../outside"]})),
            ("tools/call", {"name": "write"}),
            ("tools/call", call({"query": "North", "root": "/"})),
            ("ping", {}),
        ]
        payload = "bad json\n"
        for i, (method, params) in enumerate(requests):
            req = {"jsonrpc": "2.0", "method": method, "params": params}
            if i != 1:
                req["id"] = i
            payload += json.dumps(req) + "\n"
        proc = subprocess.run(
            [sys.executable, "-E", "-B", "-S", SERVER, "--root", self.root],
            input=payload,
            cwd=self.root,
            check=True,
            timeout=10,
            text=True,
            capture_output=True,
        )
        self.assertEqual(proc.stderr, "")
        replies = [json.loads(line) for line in proc.stdout.splitlines()]
        self.assertEqual([r["id"] for r in replies], [None, 0, 2, 3, 4, 5, 6, 7, 8])
        self.assertEqual(replies[0]["error"]["code"], -32700)
        self.assertEqual(replies[1]["result"]["protocolVersion"], "2025-06-18")
        self.assertIn("Verify specifics", replies[1]["result"]["instructions"])
        (tool,) = replies[2]["result"]["tools"]
        self.assertEqual(tool["name"], "memory_recall")
        self.assertEqual(tool["annotations"], {"readOnlyHint": True, "openWorldHint": False})
        for r in replies[3:5]:
            self.assertFalse(r["result"]["isError"])
            self.assertIn("8: - Alias: North.", r["result"]["content"][0]["text"])
        self.assertTrue(replies[5]["result"]["isError"])
        self.assertEqual(replies[6]["error"]["code"], -32602)
        self.assertTrue(replies[7]["result"]["isError"])
        self.assertEqual(replies[8]["result"], {})
        self.assertEqual([p for p in self.root.rglob("*") if p.is_file()], [self.note])
        self.assertEqual(self.note.read_text(), TEXT)
