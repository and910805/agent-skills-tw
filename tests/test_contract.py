"""Black-box tests using the same Python on either side of the CLI boundary."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SKILL = Path(__file__).resolve().parents[1] / "skills" / "cli-contract"
SCRIPT = SKILL / "scripts" / "contract.py"


def program(source, **checks):
    return dict(argv=["{python}", "-c", source], **checks)


def stdout(data, **checks):
    return program(f"import sys; sys.stdout.buffer.write({data!r})", **checks)


class ContractTest(unittest.TestCase):
    def call(self, expected, *args):
        result = subprocess.run([sys.executable, SCRIPT, *args], input=b"parent input",
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=12)
        self.assertEqual(result.returncode, expected, result)
        return result

    def report(self, expected, *args):
        result = self.call(expected, "--json", *args)
        self.assertEqual(result.stderr, b"")
        report = json.loads(result.stdout)
        self.assertIs(report["ok"], expected == 0)
        if expected == 2:
            self.assertEqual(report["cases"], [])
            self.assertIn("error", report)
        return report

    def suite(self, expected, *cases):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "suite with spaces.json"
            path.write_text(json.dumps({"cases": cases}), encoding="utf-8")
            return self.report(expected, "--suite", path)["cases"]

    def test_example_from_another_directory(self):
        rows = self.report(0, "--suite", SKILL / "examples" / "suite.json")["cases"]
        self.assertEqual([row["exit_code"] for row in rows], [0, 0, 2])

    def test_command_preserves_arguments_and_has_no_terminal_or_input(self):
        source = (
            "import sys; "
            "assert sys.argv[1:] == ['--help', '--json', 'a b & c', '--']; "
            "assert not any(s.isatty() for s in (sys.stdin, sys.stdout, sys.stderr)); "
            "assert sys.stdin.buffer.read() == b''"
        )
        result = self.call(0, "--format", "empty", "--stderr", "empty", "--",
                           sys.executable, "-c", source, "--help", "--json", "a b & c", "--")
        self.assertIn(b"PASS #1", result.stdout)

    def test_json_keys_can_have_false_or_null_values(self):
        self.report(0, "--format", "json", "--key", "ok", "--key", "value", "--",
                    sys.executable, "-c", "import json; print(json.dumps(dict(ok=False, value=None)))")

    def test_strict_json_and_presence_checks(self):
        invalid = [b'{"a":1,"a":2}', b'{"a":NaN}', b'{"a":Infinity}', b'{"a":-Infinity}',
                   b'{"a":0} trailing', b'{"a":"\xff"}', b'[{"a":1}]', b'{"b":{"a":1}}']
        rows = self.suite(1, *(stdout(data, format="json", keys=["a"]) for data in invalid))
        self.assertEqual(len(rows), len(invalid))
        self.assertTrue(all(row["exit_code"] == 0 and not row["ok"] for row in rows))
        self.assertIn("UTF-8", rows[5]["issues"][0])
        self.assertIn("key #1", rows[-1]["issues"][0])

    def test_ndjson_checks_every_line_and_allows_crlf(self):
        checks = dict(format="ndjson", keys=["id", "name"])
        record = '{"id":1,"name":"台灣\u2028測試"}'.encode()
        rows = self.suite(1, stdout(record + b"\r\n" + record, **checks),
                          stdout(record + b'\n{"id":2}\n', **checks),
                          stdout(record + b"\n\n", **checks), stdout(b"", **checks),
                          stdout(b"[]\n", format="ndjson"))
        self.assertEqual([r["ok"] for r in rows], [True, False, False, False, False])
        self.assertIn("line 2", rows[1]["issues"][0])
        self.assertIn("key #2", rows[1]["issues"][0])

    def test_checks_exit_stdout_and_stderr_together(self):
        rows = self.suite(1, program("print('debug')", exit_code=3, format="empty", stderr="nonempty"),
                          program("import sys; sys.exit('bad')", exit_code=1, stderr="nonempty"),
                          program("import sys; sys.exit('bad')", exit_code=1, error_key="error"),
                          program("import sys; sys.exit('bad')", exit_code=1, stderr="empty"))
        self.assertEqual([len(row["issues"]) for row in rows], [3, 0, 1, 1])
        self.assertIn("stderr", rows[2]["issues"][0])

    def test_bounds_each_stream_without_deadlock(self):
        size = 262144
        write = "import sys; sys.stdout.buffer.write(b'a'*262144); sys.stderr.buffer.write(b'b'*262144)"
        rows = self.suite(1, program(write, max_bytes=size),
                          stdout(b"12345", max_bytes=4),
                          program("import sys; sys.stderr.buffer.write(b'12345')", max_bytes=4))
        self.assertTrue(rows[0]["ok"])
        for row, stream in zip(rows[1:], ("stdout", "stderr")):
            self.assertIn(stream + " exceeded", row["issues"][0])

    def test_timeout_does_not_prevent_next_case(self):
        rows = self.suite(1, program("import time; time.sleep(20)", timeout=0.25),
                          program("import os,time; os.close(1); os.close(2); time.sleep(20)", timeout=0.25),
                          program("pass"))
        for row in rows[:2]:
            self.assertIn("timeout", row["issues"][0])
        self.assertTrue(rows[2]["ok"])

    def test_reports_omit_args_bodies_keys_and_missing_program(self):
        secret = "TEST_PRIVATE_STRING_98466"
        command = ["--format", "json", "--key", secret, "--", sys.executable, "-c",
                   "import sys; print(sys.argv[1]); sys.exit(sys.argv[1])", secret]
        for flags in ([], ["--json"]):
            for args in (command, ["--", secret], ["--bad-option", secret]):
                with self.subTest(flags=flags, args=args):
                    result = self.call(2 if args[0] == "--bad-option" else 1, *flags, *args)
                    self.assertNotIn(secret.encode(), result.stdout + result.stderr)

    def test_invalid_late_case_prevents_all_execution(self):
        with tempfile.TemporaryDirectory() as temp:
            marker = Path(temp) / "child_ran"
            first = program(f"from pathlib import Path; Path({str(marker)!r}).touch()")
            self.suite(2, first, program("pass", timeout=True))
            self.assertFalse(marker.exists())

    def test_rejects_invalid_suite_and_conflicting_options(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "bad.json"
            for body in (b'{"cases":[{"argv":[],"argv":["{python}","-c","pass"]}]}',
                         b'{"cases":[{"argv":["{python}"],"timeout":NaN}]}',
                         b'{"cases":[]}', b"\xff", b" " * (1024 * 1024 + 1)):
                path.write_bytes(body)
                self.report(2, "--suite", path)
        for args in ([], ["--suite", "x", "--", "y"], ["--key", "x", "--", "y"],
                     ["--timeout", "nan", "--", "y"], ["--max-bytes", "0", "--", "y"],
                     ["--error-key", "x", "--stderr", "empty", "--", "y"]):
            self.report(2, *args)
        self.suite(2, program("pass", misspelled=True))


if __name__ == "__main__":
    unittest.main()
