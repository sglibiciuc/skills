import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

PLUGIN = Path(__file__).resolve().parents[1]
SKILL = PLUGIN / "skills/decision-check"


class Lookup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def lookup(self, *terms):
        return subprocess.run([sys.executable, str(SKILL / "lookup.py"), *terms],
                              cwd=self.root, text=True, capture_output=True)

    def test_defaults(self):
        self.write("docs/adr/storage/db.md", "Accepted\nUse SQLite.")
        self.write("DECISIONS.md", "Batch exports.")
        result = self.lookup("sqlite", "EXPORT")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.splitlines(), [
            "docs/adr/storage/db.md:2:Use SQLite.", "DECISIONS.md:1:Batch exports."])

    def test_override_and_overlap(self):
        self.write(".decision-check", "# Team\nlogs\nlogs/record.md\npolicy.txt")
        self.write("logs/record.md", "old choice")
        self.write("policy.txt", "new choice")
        self.write("DECISIONS.md", "other choice")
        result = self.lookup("choice")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.splitlines(), [
            "logs/record.md:1:old choice", "policy.txt:1:new choice"])

    def test_missing_source_preserves_other_hits(self):
        self.write("DECISIONS.md", "Keep CSV.")
        result = self.lookup("csv")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Keep CSV", result.stdout)
        self.assertIn("docs/adr", result.stderr)

    def test_bad_file_does_not_hide_later_records(self):
        self.write(".decision-check", "logs")
        self.write("logs/b.md", "Keep CSV.")
        (self.root / "logs/a.md").write_bytes(b"\xff")
        result = self.lookup("csv")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Keep CSV", result.stdout)
        self.assertIn("a.md", result.stderr)

    def test_empty_config(self):
        self.write(".decision-check", "# no sources")
        self.assertEqual(self.lookup("csv").returncode, 2)

    def test_no_hits(self):
        self.write(".decision-check", "notes.md")
        self.write("notes.md", "HTML only")
        result = self.lookup("csv")
        self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_outside_root(self):
        self.write(".decision-check", "../notes.md")
        self.assertIn("Outside the project", self.lookup("csv").stderr)

    def test_config_link_outside_root(self):
        (self.root / ".decision-check").symlink_to(self.root.parent / "another-config")
        result = self.lookup("csv")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Outside the project", result.stderr)

    def test_one_skill(self):
        for manifest in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json",
                         "gemini-extension.json"):
            self.assertEqual(json.loads((PLUGIN / manifest).read_text())["name"], SKILL.name)
        self.assertEqual(list((PLUGIN / "skills").rglob("SKILL.md")), [SKILL / "SKILL.md"])
