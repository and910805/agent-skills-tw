"""Check both display languages from outside the four installed skill directories."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SKILLS = Path(__file__).resolve().parents[1] / "skills"
PREFLIGHT = SKILLS / "repo-preflight/scripts/preflight.py"
BRIEF = SKILLS / "pr-brief/scripts/brief.py"
CONTRACT = SKILLS / "cli-contract/scripts/contract.py"
DELTA = SKILLS / "test-delta/scripts/delta.py"
TW = ("--lang", "zh-TW")


class CoreLocaleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def cli(self, tool, *args, code=0):
        result = subprocess.run([sys.executable, "-I", "-X", "utf8", tool, *args],
                                cwd=self.root, capture_output=True, encoding="utf-8", timeout=15)
        self.assertEqual(result.returncode, code, result)
        return result

    def same_json(self, tool, *args, code=0):
        default = self.cli(tool, "--json", *args, code=code)
        tw = self.cli(tool, *TW, "--json", *args, code=code)
        self.assertEqual(default.stdout, tw.stdout)
        self.assertEqual(default.stderr, tw.stderr)
        return json.loads(default.stdout)

    def test_help_and_language_selection(self):
        for tool, phrase in ((PREFLIGHT, "專案目錄"), (BRIEF, "暫存"), (CONTRACT, "退出碼"), (DELTA, "基準")):
            with self.subTest(tool=tool):
                default = self.cli(tool, "--help").stdout
                self.assertEqual(default, self.cli(tool, "--lang", "en", "--help").stdout)
                self.assertIn("--lang", default)
                self.assertNotIn(phrase, default)
                localized = self.cli(tool, "--lang=zh-TW", "--help").stdout
                self.assertIn(phrase, localized)
                self.assertIn("顯示說明後結束", localized)
                self.cli(tool, "--lang", "invalid", code=2)

    def test_preflight_preserves_commands_and_directory_names(self):
        app = self.root / "Suggested checks 測試"
        app.mkdir()
        (app / "package.json").write_text('{"scripts":{"lint":"eslint"}}', encoding="utf-8")
        args = ("--depth", "1")
        output = self.cli(PREFLIGHT, *TW, *args).stdout
        self.assertIn("尚未執行", output)
        self.assertIn('"Suggested checks 測試"', output)
        self.assertIn("npm run lint", output)
        self.assertIn("鎖檔", output)
        report = self.same_json(PREFLIGHT, *args)
        self.assertIn("No manager", report["projects"][0]["warnings"][0])
        self.assertIn("目錄", self.cli(PREFLIGHT, *TW, "absent", code=2).stderr)
        self.assertIn("1 到 5", self.cli(PREFLIGHT, *TW, "--depth", "6", code=2).stderr)

    def test_brief_preserves_paths_and_status(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, capture_output=True, check=True)
        self.assertIn("沒有變更", self.cli(BRIEF, *TW, "--staged").stdout)
        self.assertTrue(self.same_json(BRIEF, "--staged")["warnings"])
        (self.root / "docs staged 文件.md").touch()
        (self.root / "z.py").touch()
        subprocess.run(["git", "add", "."], cwd=self.root, capture_output=True, check=True)
        output = self.cli(BRIEF, *TW, "--staged", "--limit", "1").stdout
        self.assertIn("暫存區", output)
        self.assertIn("A  文件", output)
        self.assertIn('"docs staged 文件.md"', output)
        self.assertIn("完整清單", output)
        self.assertEqual(self.same_json(BRIEF, "--staged")["files"][0]["area"], "docs")
        for limit in ("0", "n"):
            self.assertIn("正整數", self.cli(BRIEF, *TW, "--staged", "--limit", limit, code=2).stderr)

    def test_contract_respects_child_arguments_and_keeps_diagnostics_private(self):
        source = "import sys; assert sys.argv[1:] == ['--lang', 'zh-TW', '--json']"
        command = ("--", sys.executable, "-c", source, *TW, "--json")
        self.assertEqual(self.cli(CONTRACT, *command).stdout, "PASS #1 - exit 0\n")
        self.assertIn("通過 #1", self.cli(CONTRACT, *TW, *command).stdout)
        secret = "PRIVATE_FIELD_453"
        args = ("--format", "ndjson", "--key", secret, "--", sys.executable, "-c",
                "import sys; print('{}'); print(sys.argv[1], file=sys.stderr)", secret)
        failure = self.cli(CONTRACT, *TW, *args, code=1)
        self.assertIn("失敗 #1", failure.stdout)
        self.assertIn("第 1 行", failure.stdout)
        self.assertNotIn(secret, failure.stdout + failure.stderr)
        self.assertIn("key #1", self.same_json(CONTRACT, *args, code=1)["cases"][0]["issues"][0])
        bad = self.cli(CONTRACT, *TW, "--unknown", secret, code=2)
        self.assertIn("選項有誤", bad.stderr)
        self.assertNotIn(secret, bad.stderr + bad.stdout)
        self.assertIn("error", self.same_json(CONTRACT, "--unknown", secret, code=2))

    def test_contract_suite_accepts_lang(self):
        suite = SKILLS / "cli-contract/examples/suite.json"
        self.assertIn("通過 #3", self.cli(CONTRACT, *TW, "--suite", suite).stdout)
        self.assertIn("測試檔", self.cli(CONTRACT, *TW, "--suite", "missing", code=2).stderr)

    def test_delta_translates_results_but_not_identifiers(self):
        before = self.root / "before.xml"
        after = self.root / "after.xml"
        template = '<testsuite name="failed"><testcase name="new_failure 付款">{}</testcase></testsuite>'
        before.write_text(template.format(""), encoding="utf-8")
        after.write_text(template.format("<failure>private-log</failure>"), encoding="utf-8")
        output = self.cli(DELTA, *TW, before, after, code=1).stdout
        self.assertIn("新增失敗", output)
        self.assertIn("通過 -> 失敗", output)
        self.assertIn('["failed", "", "new_failure 付款"]', output)
        self.assertNotIn("private-log", output)
        self.assertEqual(self.same_json(DELTA, before, after, code=1)["blocked_by"], ["new_failure"])
        after.write_text("<testsuite/>", encoding="utf-8")
        self.assertIn("目前報告：找不到測試案例", self.cli(DELTA, *TW, before, after, code=2).stderr)
