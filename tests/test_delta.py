import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

DELTA = Path(__file__).resolve().parents[1] / "skills/test-delta/scripts/delta.py"
GOOD = '<testcase name="付款"/>'
BAD = '<testcase name="付款"><failure>private-log</failure></testcase>'


class DeltaTests(unittest.TestCase):
    def compare(self, before, after, status, *args):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, body in (("old", before), ("new", after)):
                xml = f'<testsuites xmlns="urn:junit"><testsuite name="cart">{body}</testsuite></testsuites>'
                (root / name).write_text(xml, encoding="utf-8")
            run = subprocess.run([sys.executable, DELTA, "old", "new", "--json", *args], cwd=root,
                                 capture_output=True, timeout=10)
            self.assertEqual(run.returncode, status, run.stderr or run.stdout)
            self.assertNotIn(b"private-log", run.stdout + run.stderr)
            self.assertNotIn(b"Traceback", run.stderr)
            if status != 2:
                return json.loads(run.stdout)

    def test_new_failure(self):
        report = self.compare(GOOD, BAD, 1)
        self.assertEqual(report["blocked_by"], ["new_failure"])
        self.assertEqual(report["changes"][0]["case"], "付款")

    def test_old_failures_strict_only(self):
        self.assertEqual(self.compare(BAD, BAD, 0)["totals"], {"still_failing": 1})
        self.assertEqual(self.compare(BAD, BAD, 1, "--strict")["blocked_by"], ["still_failing"])

    def test_skip_is_not_a_fix(self):
        skip = '<testcase name="付款"><skipped/></testcase>'
        self.assertEqual(self.compare(BAD, skip, 1)["totals"], {"now_skipped": 1})
        self.assertEqual(self.compare(skip, GOOD, 0)["totals"], {"resumed": 1})

    def test_missing_and_added(self):
        other = '<testcase name="另一項"/>'
        self.assertEqual(self.compare(GOOD, other, 1)["totals"], {"missing": 1, "added": 1})
        self.assertEqual(self.compare(BAD, GOOD + other, 0)["totals"], {"fixed": 1, "added": 1})

    def test_malformed_duplicate_and_empty(self):
        for body in ["", GOOD * 2, "<testcase/>", "<broken>"]:
            with self.subTest(body=body):
                self.compare(body, GOOD, 2)

    def test_class_disambiguates_same_case(self):
        case = '<testcase classname="other" name="付款"><error>private-log</error></testcase>'
        self.assertEqual(self.compare(GOOD, GOOD + case, 1)["after"], {"error": 1, "passed": 1})
