"""Check eval-matrix presentation without changing the experiment or machine output."""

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
ZH = ("--lang", "zh-TW")


class MatrixLocaleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.sheet = self.directory / "output.json"

    def cli(self, *args, code=0):
        result = subprocess.run(
            [sys.executable, "-B", SCRIPT, *args], cwd=self.directory,
            capture_output=True, encoding="utf-8", timeout=15,
        )
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        self.assertEqual(result.stdout if code == 2 else result.stderr, "")
        return result.stderr if code == 2 else result.stdout

    def test_language_is_global_and_help_covers_each_subcommand(self):
        self.assertIn("配對比較", self.cli(*ZH, "--help"))
        self.assertIn("display language", self.cli("--lang=en", "--help"))
        for cmd, expected in (("prepare", "不覆寫"), ("grade", "標準答案"), ("compare", "通過率")):
            with self.subTest(cmd=cmd):
                self.assertIn(expected, self.cli("--lang=zh-TW", cmd, "--help"))
        self.cli("compare", PLAN, EXAMPLE, *ZH, code=2)
        self.cli("--lang", "unknown", "compare", PLAN, EXAMPLE, code=2)

    def test_default_is_english_and_chinese_preserves_names_and_counts(self):
        args = ("compare", PLAN, EXAMPLE)
        default = self.cli(*args)
        self.assertIn("PASS  copy-v1 -> copy-v2  paired 4/4", default)
        self.assertEqual(default, self.cli("--lang", "en", *args))
        output = self.cli("--lang=zh-TW", *args)
        for expected in ("通過  copy-v1 -> copy-v2", "已配對 4/4", "50.0% -> 75.0%",
                         "+25.0 個百分點", "進步 (1)", "兩版皆失敗 (1)", "empty  第 2 次"):
            self.assertIn(expected, output)

    def test_prepare_and_grade_only_change_the_display(self):
        for args, expected in ((("prepare", PLAN), "8 筆空白"), (("grade", PLAN, RESPONSES), "已評分 8/8")):
            with self.subTest(command=args[0]):
                other = self.directory / (args[0] + ".json")
                self.cli(*args, "--out", other)
                self.assertIn(expected, self.cli(*ZH, *args, "--out", self.sheet))
                self.assertIn("已存在", self.cli(*ZH, *args, "--out", self.sheet, code=2))
                self.assertEqual(self.sheet.read_bytes(), other.read_bytes())
                self.sheet.unlink()

    def test_gate_reasons_and_json_are_consistent(self):
        data = json.loads(EXAMPLE.read_bytes())
        data["runs"][1].update(passed=False, tokens=106, cost_usd_micros=131)
        self.sheet.write_text(json.dumps(data), encoding="utf-8")
        args = ("compare", PLAN, self.sheet, "--min-pass-pct", "90",
                "--max-extra-tokens", "0", "--max-extra-cost-usd-micros", "0")
        output = self.cli(*ZH, *args, code=1)
        for reason in ("退步案例超過 0 組", "新版通過率低於 90%", "token 用量增加超過", "費用增加超過"):
            self.assertIn("未達門檻：" + reason, output)
        en = self.cli(*args, "--json", code=1)
        self.assertIn("candidate pass rate below 90%", en)
        self.assertEqual(en, self.cli(*ZH, *args, "--json", code=1))

    def test_unscored_pairs_are_not_zeroes(self):
        self.cli(*ZH, "prepare", PLAN, "--out", self.sheet)
        args = ("compare", PLAN, self.sheet, "--max-extra-tokens", "0", "--max-extra-cost-usd-micros", "0")
        output = self.cli(*ZH, *args, code=1)
        for expected in ("已配對 0/4", "無可用資料", "4 組配對缺少評分", "token 用量紀錄不完整", "費用紀錄不完整"):
            self.assertIn(expected, output)

    def test_errors_preserve_json_and_point_to_the_invalid_input(self):
        data = json.loads(EXAMPLE.read_bytes())
        data["runs"][0]["trial"] = 0
        args = ("compare", PLAN, self.sheet)
        for raw, expected in (('{', "第 1 行"), ('{"a":1,"a":2}', "重複"), (json.dumps(data), "runs[0] 的 trial")):
            with self.subTest(expected=expected):
                self.sheet.write_text(raw, encoding="utf-8")
                self.assertIn(expected, self.cli(*ZH, *args, code=2))
                en = self.cli(*args, "--json", code=2)
                self.assertIn("error", json.loads(en))
                self.assertEqual(en, self.cli(*ZH, *args, "--json", code=2))
                self.assertEqual(raw, self.sheet.read_text(encoding="utf-8"))
        self.assertIn("非負整數", self.cli(*ZH, *args, "--max-regressions", "-1", code=2))
        self.assertIn("0 到 100", self.cli(*ZH, *args, "--min-pass-pct", "101", code=2))


if __name__ == "__main__":
    unittest.main()
