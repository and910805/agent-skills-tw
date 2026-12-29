"""End-to-end checks for the offline eval-matrix CLI."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL = Path(__file__).resolve().parents[1] / "skills" / "eval-matrix"
SCRIPT = SKILL / "scripts" / "matrix.py"
PLAN = SKILL / "examples" / "plan.json"
EXAMPLE = SKILL / "examples" / "runs.json"
RESPONSES = SKILL / "examples" / "responses.json"


class MatrixTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.sheet = self.directory / "results.json"
        self.data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        self.rows = self.data["runs"]

    def cli(self, *args, code=0):
        result = subprocess.run(
            [sys.executable, "-B", SCRIPT, *args], cwd=self.directory,
            capture_output=True, encoding="utf-8", timeout=15,
        )
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        return result.stderr if code == 2 else result.stdout

    def compare(self, *flags, code=0):
        self.sheet.write_text(json.dumps(self.data), encoding="utf-8")
        out = self.cli("compare", PLAN, self.sheet, "--json", *flags, code=code)
        return json.loads(out)

    def test_example_and_exact_threshold(self):
        self.assertIn("paired 4/4", self.cli("compare", PLAN, EXAMPLE))
        self.rows.reverse()
        report = self.compare("--min-pass-pct", "75")
        self.assertTrue(report["ok"])
        self.assertEqual(report["pass_pct"], dict(baseline=50, candidate=75, delta=25))
        self.assertEqual(report["tokens"], dict(pairs=4, baseline=420, candidate=400, delta=-20))
        self.assertEqual(report["cost_usd_micros"]["delta"], -20)
        self.assertEqual(report["gains"], [dict(task="empty", trial=1)])
        self.assertEqual(report["both_failed"], [dict(task="empty", trial=2)])
        self.assertFalse(self.compare("--min-pass-pct", "76", code=1)["ok"])

    def test_counterbalance_and_exclusive_create(self):
        meta = json.loads(self.cli("prepare", PLAN, "--out", self.sheet, "--json"))
        self.assertEqual(meta["runs"], 8)
        original = self.sheet.read_bytes()
        prepared = json.loads(original)
        self.assertEqual(prepared["plan_sha256"], self.data["plan_sha256"])
        self.assertEqual([r["version"] for r in prepared["runs"][::2]],
                         ["copy-v1", "copy-v2", "copy-v2", "copy-v1"])
        self.assertTrue(all(r["passed"] is None for r in prepared["runs"]))
        self.cli("prepare", PLAN, "--out", self.sheet, code=2)
        self.assertEqual(self.sheet.read_bytes(), original)
        report = json.loads(self.cli("compare", PLAN, self.sheet, "--json", code=1))
        self.assertEqual(report["paired"], 0)
        self.assertIsNone(report["pass_pct"]["candidate"])
        self.assertEqual(len(report["missing"]), 4)

    def test_gain_does_not_hide_regression(self):
        self.rows[1]["passed"] = False
        report = self.compare(code=1)
        self.assertEqual(report["pass_pct"]["delta"], 0)
        self.assertEqual(report["regressions"], [dict(task="dedup", trial=1)])
        self.assertTrue(self.compare("--max-regressions", "1")["ok"])

    def test_grade_example_preserves_metrics_and_refuses_overwrite(self):
        args = ("grade", PLAN, RESPONSES, "--out", self.sheet, "--json")
        result = json.loads(self.cli(*args))
        self.assertEqual(result["graded"], 8)
        self.assertEqual(json.loads(self.sheet.read_bytes()), self.data)
        self.assertIn("paired 4/4", self.cli("compare", PLAN, self.sheet))
        self.cli(*args, code=2)
        self.assertEqual(json.loads(self.sheet.read_bytes()), self.data)

    def test_grade_text_and_json_semantics(self):
        source = self.directory / "answers.json"
        data = json.loads(RESPONSES.read_bytes())
        data["expected"]["empty"] = {"json": {"a": [1], "b": 2}}
        rows = data["runs"]
        rows[0]["response"] += "\n"
        rows[1]["response"] = None
        rows[2]["response"] = '{"b": 2, "a": [1.0]}'
        rows[3]["response"] = '{"a": [true], "b": 2}'
        rows[6]["response"] = '{"a": [0], "a": [1], "b": 2}'
        rows[7]["response"] = '{"a": [1.00000000000000001], "b": 2}'
        source.write_text(json.dumps(data), encoding="utf-8")
        self.assertIn("7/8", self.cli("grade", PLAN, source, "--out", self.sheet))
        scored = json.loads(self.sheet.read_bytes())["runs"]
        self.assertEqual([r["passed"] for r in scored],
                         [False, None, True, False, True, True, False, False])
        report = json.loads(self.cli("compare", PLAN, self.sheet, "--json", code=1))
        self.assertEqual(report["missing"], [dict(task="dedup", trial=1, versions=["copy-v2"])])

    def test_grade_requires_complete_valid_spec_and_string_response(self):
        data = json.loads(RESPONSES.read_bytes())
        source = self.directory / "answers.json"
        bad_rules = [{}, {"exact": None}, {"json": [], "exact": "[]"}, {"code": "1+1"}]
        for rule in bad_rules + [{"json": []}]:
            with self.subTest(rule=rule):
                data["expected"]["empty"] = rule
                if rule == {"json": []}:
                    data["runs"][2]["response"] = []
                source.write_text(json.dumps(data), encoding="utf-8")
                self.cli("grade", PLAN, source, "--out", self.sheet, code=2)
                self.assertFalse(self.sheet.exists())

    def test_missing_both_and_one_unscored(self):
        self.rows[2]["passed"] = None
        del self.rows[:2]
        report = self.compare(code=1)
        self.assertEqual(report["paired"], 2)
        self.assertEqual(report["missing"], [
            dict(task="dedup", trial=1, versions=["copy-v1", "copy-v2"]),
            dict(task="empty", trial=1, versions=["copy-v2"]),
        ])
        self.assertEqual(report["tokens"]["baseline"], 210)
        self.assertEqual(report["pass_pct"]["delta"], 0)

    def test_budget_coverage_and_boundaries(self):
        self.rows[1].update(tokens=106, cost_usd_micros=131)
        flags = ["--max-extra-tokens", "0", "--max-extra-cost-usd-micros", "0"]
        self.assertEqual(len(self.compare(*flags, code=1)["failures"]), 2)
        flags[1] = flags[3] = "1"
        self.assertTrue(self.compare(*flags)["ok"])
        self.rows[0]["cost_usd_micros"] = None
        self.assertEqual(self.compare()["cost_usd_micros"],
                         dict(pairs=3, baseline=450, candidate=450, delta=0))
        self.assertEqual(len(self.compare(*flags, code=1)["failures"]), 1)
        for row in self.rows:
            row["tokens"] = None
        self.assertIsNone(self.compare()["tokens"]["delta"])

    def test_bad_row_values(self):
        for field, value in (("trial", True), ("trial", 3), ("tokens", -1), ("passed", 1),
                             ("task", "new"), ("version", ""), ("cost_usd_micros", 0.1)):
            with self.subTest(field=field, value=value):
                old = self.rows[0][field]
                self.rows[0][field] = value
                self.assertIn("error", self.compare(code=2))
                self.rows[0][field] = old

    def test_duplicate_runs_and_changed_plan(self):
        self.rows.append(self.rows[0])
        self.assertIn("duplicate", self.compare(code=2)["error"])
        changed = self.directory / "plan.json"
        plan = json.loads(PLAN.read_text(encoding="utf-8"))
        plan["tasks"]["dedup"] += " Changed rubric."
        changed.write_text(json.dumps(plan), encoding="utf-8")
        self.assertIn("different plan", self.cli("compare", changed, EXAMPLE, code=2))
        changed.write_text('{"tasks": {"x": "a", "x": "b"}}', encoding="utf-8")
        self.assertIn("duplicate", self.cli("prepare", changed, "--out", self.sheet, code=2))


if __name__ == "__main__":
    unittest.main()
