"""Exercise the extracted installer under a disposable HOME with no real profiles."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date

KIT = Path(__file__).resolve().parents[2]


class Setup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="memory test ")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.store = self.home / ".agent-memory"
        self.bin = self.home / ".local/bin/agent-memory"
        self.install = KIT / "install.sh"
        self.env = dict(PATH=os.environ["PATH"], HOME=str(self.home), PYTHON=sys.executable,
                        CODEX_HOME=str(self.home / ".codex"),
                        CLAUDE_CONFIG_DIR=str(self.home / ".claude"))

    def launch(self, *cmd, ok=True, data=None):
        p = subprocess.run(cmd, env=self.env, cwd=self.home, capture_output=True,
                           text=True, input=data, timeout=60)
        self.assertEqual(p.returncode == 0, ok, p.stderr + p.stdout)
        return p.stdout

    def test_roundtrip(self):
        self.launch(self.install, "--client", "none")
        self.assertFalse((self.store / ".work").exists())
        self.assertFalse((self.home / ".codex").exists())
        request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                   "params": {"name": "memory_recall", "arguments": {"query": "Juniper"}}}
        self.assertIn("no_match", self.launch(self.bin, "serve", data=json.dumps(request)+"\n"))
        note = self.store / "org/example.md"
        note.write_text(f"""---
name: example
type: org
description: Synthetic contact
source: owner {date.today()}
verified: {date.today()}
---
- Alias: Juniper.
""")
        self.launch(self.bin, "lint", "--write")
        before = note.read_bytes()
        self.launch(self.install, "--client", "none")
        self.assertEqual(note.read_bytes(), before)
        self.assertIn("example.md", self.launch(self.bin, "serve", data=json.dumps(request)+"\n"))
        self.launch(self.bin, "doctor")
        if shutil.which("git"):
            self.launch("git", "-C", self.store, "init", "-q")
            self.launch("git", "-C", self.store, "add", ".")
            self.launch("git", "-C", self.store, "-c", "user.name=Test", "-c",
                        "user.email=test@example.invalid", "commit", "-qm", "Test")
            self.launch("sh", self.store / "tools/draft.sh", "open", "owner")
            self.assertTrue((self.store / ".work/draft/tools/lint.py").exists())

    def test_unmanaged(self):
        self.store.mkdir()
        self.launch(self.install, "--client", "none", ok=False)
        self.assertFalse(self.bin.exists())

    @unittest.skipUnless(shutil.which("claude") and shutil.which("codex"), "Needs both clients")
    def test_native_profiles(self):
        files = [self.home / ".codex/AGENTS.md", self.home / ".claude/CLAUDE.md"]
        for path in files:
            path.parent.mkdir()
            path.write_text("Original guidance.\n")
        for _ in range(2):
            self.launch(self.install, "--client", "both")
            for path in files:
                self.assertEqual(path.read_text().count("memory_recall"), 1)
        self.assertIn("Connected", self.launch("claude", "mcp", "get", "memory"))
        self.launch(self.bin, "disconnect", "--client", "both")
        for path in files:
            self.assertEqual(path.read_text(), "Original guidance.\n")
        self.launch("codex", "mcp", "add", "memory", "--", "/bin/true")
        self.launch(self.install, "--client", "both", ok=False)
        self.assertIn("/bin/true", self.launch("codex", "mcp", "get", "memory"))
        self.launch("claude", "mcp", "get", "memory", ok=False)
