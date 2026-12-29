"""Exercise the offline CLI on real workspaces, without starting a model."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "skills/skill-eval/scripts/skill_eval.py"


class SkillEvalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        # Include workspaces created by prep in this test's cleanup.
        self.env = dict(os.environ, TMPDIR=temp.name, TEMP=temp.name, TMP=temp.name)
        self.out = self.root / "out"
        self.check = self.root / "check script.py"
        self.check.write_text("print('PASS build')\n", encoding="utf-8")
        (self.root / "fixture").mkdir()
        self.config = {
            "skill": "demo", "arms": {"none": None}, "runs": 1,
            "tasks": [{"id": "t", "prompt": "Build", "fixture": "fixture",
                       "check": self.check.name}],
        }

    def cli(self, *args, success=True):
        result = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPT), *args],
                                cwd=self.root, env=self.env, capture_output=True, timeout=20,
                                text=True, encoding="utf-8")
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def prep(self, **changes):
        (self.root / "config.json").write_text(json.dumps(dict(self.config, **changes)),
                                               encoding="utf-8")
        self.cli("prep", "config.json", "out")
        key = json.loads((self.out / "key.json").read_text(encoding="utf-8"))
        for entry in key.values():
            self.assertIn(self.root, Path(entry["workspace"]).resolve().parents)
        self.ids = list(key)
        self.folder = self.out / "runs" / self.ids[0]

    def test_python_checks_and_report(self):
        self.prep(runs=2)
        self.check.write_text(
            "import os, sys\n"
            "from pathlib import Path\n"
            "assert Path.cwd().name == 'fixture'\n"
            "assert os.environ['RUN_COMMANDS'] == ''\n"
            "assert all(Path(os.environ[k]).is_file() for k in ('RUN_DIFF', 'RUN_ANSWER'))\n"
            "print('diagnostic')\n"
            "print('PASS  編譯成功  ')\n"
            "print('FAIL lint rules')\n"
            "print('PASS ignored', file=sys.stderr)\n", encoding="utf-8")
        self.cli("grade", "out", "--no-transcripts")
        info = json.loads((self.folder / "graded.json").read_text(encoding="utf-8"))
        self.assertEqual(info["checks"], {"編譯成功": True, "lint rules": False})
        self.assertIsNone(info["opened"])
        self.assertIn("PASS ignored", (self.folder / "check.log").read_text(encoding="utf-8"))
        report = self.cli("report", "out").stdout
        self.assertIn("| 編譯成功 | 2/2 |", report)
        self.assertIn("| lint rules | 0/2 |", report)

    def test_duplicate_names_are_rejected_with_log(self):
        self.prep()
        for first, second in (("FAIL", "PASS"), ("PASS", "FAIL"), ("PASS", "PASS")):
            with self.subTest(first=first, second=second):
                lines = f"{first} build\n{second}  build  \n"
                self.check.write_text(f"print({lines!r}, end='')\n", encoding="utf-8")
                result = self.cli("grade", "out", "--no-transcripts", success=False)
                self.assertIn("duplicate check name 'build'", result.stderr)
                self.assertIn(self.ids[0], result.stderr)
                log = self.folder / "check.log"
                self.assertIn(str(log), result.stderr)
                self.assertEqual(log.read_text(encoding="utf-8"), lines)
                self.assertFalse((self.folder / "graded.json").exists())

    def test_empty_names_and_no_results_are_errors(self):
        self.prep()
        for lines, error in (("PASS build\nFAIL  ", "empty check name"), ("log", "0 results")):
            with self.subTest(lines=lines):
                self.check.write_text(f"print({lines!r})\n", encoding="utf-8")
                result = self.cli("grade", "out", "--no-transcripts", success=False)
                self.assertIn(error, result.stderr)

    def test_failed_regrade_invalidates_previous_batch(self):
        self.prep(runs=2)
        self.cli("grade", "out", "--no-transcripts")
        self.assertIn("| build | 2/2 |", self.cli("report", "out").stdout)
        self.check.write_text("print('PASS build')\nraise SystemExit(3)\n", encoding="utf-8")
        result = self.cli("grade", "out", "--no-transcripts", success=False)
        self.assertIn("exited 3", result.stderr)
        for run_id in self.ids:
            self.assertFalse((self.out / "packets" / f"{run_id}.md").exists())
            self.assertFalse((self.out / "runs" / run_id / "graded.json").exists())
        report = self.cli("report", "out").stdout
        self.assertNotIn("| build |", report)
        self.assertEqual(report.count("not graded"), 2)

    def test_timeout_preserves_partial_output(self):
        self.prep()
        self.check.write_text("import time\nprint('PASS early')\ntime.sleep(60)\n",
                              encoding="utf-8")
        result = self.cli("grade", "out", "--no-transcripts", "--timeout", "1", success=False)
        self.assertIn("timed out after 1s", result.stderr)
        self.assertIn("PASS early", (self.folder / "check.log").read_text(encoding="utf-8"))
        self.assertFalse((self.folder / "graded.json").exists())

    def test_invalid_config_is_rejected_before_creating_runs(self):
        for key, value in (("runs", 0), ("runs", True), ("runs", 1.5), ("arms", {}),
                           ("tasks", []), ("tasks", [{}]), ("skill", "../demo"),
                           ("max_usd_per_run", -1), ("max_usd_per_run", float("inf")),
                           ("max_usd_per_run", float("nan")), ("max_usd_per_run", True)):
            with self.subTest(key=key, value=value):
                config = {**self.config, key: value}
                (self.root / "config.json").write_text(json.dumps(config), encoding="utf-8")
                result = self.cli("prep", "config.json", "out", success=False)
                self.assertIn(key, result.stderr)
                self.assertFalse(self.out.exists())
                self.assertFalse(list(self.root.glob("w-*")))

    def test_invalid_timeout_is_rejected(self):
        result = self.cli("grade", "out", "--timeout", "0", success=False)
        self.assertIn("positive integer", result.stderr)

    @unittest.skipIf(os.name == "nt", "requires POSIX executable scripts")
    def test_native_check_script_still_works(self):
        self.check = self.root / "check.sh"
        self.check.write_text("#!/bin/sh\necho PASS shell\n", encoding="utf-8")
        self.check.chmod(0o755)
        self.config["tasks"][0]["check"] = self.check.name
        self.prep()
        self.cli("grade", "out", "--no-transcripts")
        self.assertIn("| shell | 1/1 |", self.cli("report", "out").stdout)


if __name__ == "__main__":
    unittest.main()
