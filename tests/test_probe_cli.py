import json
import subprocess
import sys
import unittest
from pathlib import Path

PROBE = Path(__file__).resolve().parents[1] / "skills/agent-cli/scripts/probe-cli.py"


def run_probe(*args):
    return subprocess.run([sys.executable, PROBE, *args], capture_output=True, timeout=10)


class ProbeTests(unittest.TestCase):
    def probe_python(self, code, rules, *options):
        result = run_probe(*options, "--", sys.executable, "-c", code)
        self.assertEqual(result.returncode, int(bool(rules)), result.stderr or result.stdout)
        self.assertEqual(result.stderr, b"")
        report = json.loads(result.stdout)
        self.assertEqual([f["rule"] for f in report["findings"]], rules)
        return report

    def assert_probe(self, output, fmt, rules):
        data = output.encode("utf-8")
        report = self.probe_python(f"import sys; sys.stdout.buffer.write({data!r})", rules, "--json")
        self.assertEqual(report["stdout"]["format"], fmt)
        self.assertEqual(report["stdout"]["bytes"], len(data))
        self.assertEqual(report["stdout"]["tail"], output.strip()[-300:])

    def test_json_rejects_nan(self):
        self.assert_probe('{"x":NaN}', "text", ["json"])

    def test_json_rejects_infinity(self):
        self.assert_probe('{"x":Infinity}', "text", ["json"])

    def test_json_rejects_negative_infinity(self):
        self.assert_probe('{"x":-Infinity}', "text", ["json"])

    def test_ndjson_rejects_nan(self):
        self.assert_probe('{"x":1}\n{"x":NaN}\n', "text", ["json"])

    def test_ndjson_rejects_infinity(self):
        self.assert_probe('{"x":1}\n{"x":Infinity}\n', "text", ["json"])

    def test_ndjson_rejects_negative_infinity(self):
        self.assert_probe('{"x":1}\n{"x":-Infinity}\n', "text", ["json"])

    def test_json_accepts_quoted_nan_and_numbers(self):
        self.assert_probe('{"label":"NaN","x":42,"large":1e400}', "json", [])

    def test_valid_ndjson(self):
        self.assert_probe('{"x":1}\n{"x":2}\n', "ndjson", [])

    def test_ndjson_crlf_and_unicode_in_strings(self):
        self.assert_probe('{"x":"台灣\u2028🧭"}\r\n\r\n{"x":2}\r\n', "ndjson", [])

    def test_ndjson_rejects_other_record_separators(self):
        for delimiter in ["\r", "\v", "\u2028"]:
            with self.subTest(delimiter=delimiter):
                self.assert_probe("1" + delimiter + "2", "text", ["json"])

    def test_long_json_integer(self):
        self.assert_probe("7" * 5000, "json", [])

    def test_deep_malformed_input_produces_a_report(self):
        self.assert_probe("[" * 5000, "text", ["json"])

    def test_invalid_utf8_is_not_json_and_byte_counts_are_exact(self):
        report = self.probe_python(
            r"""import sys; sys.stdout.buffer.write(b'"\xff"')""",
            ["json"], "--json", "--max-bytes", "3",
        )
        self.assertEqual(report["stdout"]["format"], "text")
        self.assertEqual(report["stdout"]["bytes"], 3)
        self.assertEqual(report["stdout"]["tail"], '"\ufffd"')

    def test_stderr_ndjson_on_expected_failure(self):
        report = self.probe_python(
            r"""import sys; sys.stderr.buffer.write(b'{}\n{"error":1}\n'); sys.exit(3)""",
            [], "--expect", "fail", "--json",
        )
        self.assertEqual(report["exit_code"], 3)
        self.assertEqual(report["stderr"]["format"], "ndjson")

    def test_silent_failure(self):
        self.probe_python("raise SystemExit(2)", ["silent-failure"], "--expect", "fail")

    def test_timeout(self):
        report = self.probe_python("import time; time.sleep(15)", ["hang"], "--timeout", "0.2")
        self.assertIsNone(report["exit_code"])

    def test_unattended_command_receives_eof(self):
        self.probe_python(
            "import sys; assert not sys.stdin.isatty() and sys.stdin.read() == ''",
            [],
        )

    def test_prompt_ansi_and_size(self):
        report = self.probe_python(
            r"print('\x1b[31mPress enter\x1b[0m')", ["prompt", "ansi", "large-output"],
            "--max-bytes", "10",
        )
        self.assertEqual(report["stdout"]["tail"], "Press enter")

    def test_invalid_limits(self):
        for option, value in [
            ("--timeout", "nan"), ("--timeout", "inf"), ("--timeout", "0"),
            ("--timeout", "-1"), ("--max-bytes", "-1"),
        ]:
            with self.subTest(option=option, value=value):
                result = run_probe(option, value, "--", sys.executable, "-c", "pass")
                self.assertEqual(result.returncode, 2)
                self.assertIn(option.encode(), result.stderr)
                self.assertNotIn(b"Traceback", result.stderr)

    def test_missing_program(self):
        result = run_probe("--", PROBE.parent / "no-such-probe-program")
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"cannot run", result.stderr)
        self.assertNotIn(b"Traceback", result.stderr)
