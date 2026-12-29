import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / "skills/pr-brief/scripts/brief.py"


class BriefTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Local Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.write("docs/a.md", "initial\n")
        self.git("add", ".")
        self.git("commit", "-qm", "start")
        self.git("switch", "-qc", "new")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def write(self, path, body="local-only-777\n"):
        target = self.root / path
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_text(body, encoding="utf-8")

    def brief(self, *args, fail=False):
        run = subprocess.run([sys.executable, TOOL, "--repo", self.root / "docs", "--json", *args],
                             capture_output=True, timeout=20)
        self.assertEqual(run.returncode, 2 if fail else 0, run.stderr)
        self.assertNotIn(b"local-only-777", run.stdout)
        if not fail:
            return json.loads(run.stdout)

    def test_branch_ignores_upstream_and_local_changes(self):
        self.git("switch", "-q", "main")
        self.write("upstream.py")
        self.git("add", ".")
        self.git("commit", "-qm", "advance base")
        self.git("switch", "-q", "new")
        self.write("tests/test_case.py")
        self.git("add", ".")
        self.git("commit", "-qm", "local-only-777")
        self.write("extra.py")
        report = self.brief("--base", "main")
        self.assertNotEqual(report["base"], report["merge_base"])
        self.assertEqual(report["files"], [{"status": "A", "path": "tests/test_case.py", "area": "tests"}])
        self.assertTrue(report["warnings"])

    def test_distinguishes_staged_untracked_and_ignored(self):
        self.write("docs/文件 1.md")
        self.git("add", ".")
        self.write("notes.py")
        self.write(".git/info/exclude", "omitted.tmp\n")
        self.write("omitted.tmp")
        staged = self.brief("--staged")
        self.assertEqual(staged["file_count"], 1)
        self.assertEqual(staged["files"][0]["path"], "docs/文件 1.md")
        all_changes = self.brief("--working")
        self.assertEqual(all_changes["file_count"], 2)
        self.assertIn({"status": "?", "path": "notes.py", "area": "other"}, all_changes["files"])

    def test_rename_keeps_both_filenames(self):
        self.git("mv", "docs/a.md", "docs/b.md")
        files = self.brief("--staged")["files"]
        self.assertEqual(files, [{"status": "R", "path": "docs/b.md", "from": "docs/a.md", "area": "docs"}])

    def test_empty_and_invalid_scopes(self):
        self.assertEqual(self.brief("--staged")["file_count"], 0)
        self.brief("--base", "absent-branch-3272", fail=True)
        self.brief("--staged", "--working", fail=True)
        self.brief(fail=True)
