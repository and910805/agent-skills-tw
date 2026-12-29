"""Check the standalone Rust CLIs in both languages without requiring Cargo."""

from contextlib import redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


SKILLS = Path(__file__).resolve().parents[1] / "skills"
PLAN = SKILLS / "cargo-plan/scripts/cargo_plan.py"
REPLAY = SKILLS / "rust-regression/scripts/replay.py"
spec = importlib.util.spec_from_file_location("replay_locale", REPLAY)
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)


def invoke(script, *args):
    # A pipe with a non-UTF-8 default must still carry both languages intact.
    return subprocess.run([sys.executable, "-B", script, *args], capture_output=True,
                          encoding="utf-8", env=dict(os.environ, PYTHONIOENCODING="ascii"),
                          timeout=15)


class RustLocaleTests(unittest.TestCase):
    def test_language_precedes_help_and_defaults_to_english(self):
        for script, label in ((PLAN, "工作區"), (REPLAY, "整合測試")):
            with self.subTest(script=script):
                default = invoke(script, "--help")
                self.assertEqual(default.returncode, 0)
                self.assertEqual(default.stdout, invoke(script, "--lang", "en", "--help").stdout)
                self.assertIn("--lang", default.stdout)
                zh = invoke(script, "--lang", "zh-TW", "--help")
                self.assertEqual(zh.returncode, 0, zh.stderr)
                self.assertIn(label, zh.stdout)
                self.assertIn("顯示說明", zh.stdout)
                self.assertEqual(zh.stdout, invoke(script, "--help", "--lang=zh-TW").stdout)
                self.assertEqual(invoke(script, "--lang", "invalid").returncode, 2)

    def test_plan_localizes_text_and_warnings_but_preserves_json(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "Cargo.toml").write_text('[package]\nname="parser"\n', encoding="utf-8")
            (root / "tests").mkdir()
            (root / "tests/decode.rs").touch()
            (root / "target").mkdir()
            (root / "target/data").write_bytes(b"123")
            args = (root, "--footprint", "--changed", "Cargo.toml")
            default = invoke(PLAN, *args)
            english = invoke(PLAN, *args, "--lang", "en")
            self.assertEqual((english.stdout, english.stderr), (default.stdout, default.stderr))
            self.assertIn("[0] .  cargo test --locked --offline -p parser", default.stdout)
            self.assertIn("warning: Cargo.lock absent", default.stderr)
            zh = invoke(PLAN, *args, "--lang", "zh-TW")
            self.assertEqual(zh.returncode, 0, zh.stderr)
            for label in ("相依距離 0", "cargo test --locked --offline -p parser",
                          "候選目標 decode", "3 位元組", "無法讀取 0 項"):
                self.assertIn(label, zh.stdout)
            self.assertIn("缺少 Cargo.lock", zh.stderr)
            self.assertIn("全部套件", zh.stderr)
            report = invoke(PLAN, *args, "--json")
            self.assertEqual(report.stdout, invoke(PLAN, *args, "--lang", "zh-TW", "--json").stdout)
            self.assertIn("Cargo.lock absent", json.loads(report.stdout)["warnings"][0])

    def test_localized_input_errors_exit_two(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "Cargo.toml").write_text('[package]\nname="parser"', encoding="utf-8")
            plan = invoke(PLAN, root, "-p", "unknown", "--lang", "zh-TW")
            self.assertEqual(plan.returncode, 2)
            self.assertIn("找不到套件 unknown", plan.stderr)
            bad = invoke(REPLAY, root, root, "--member", "../outside", "--case", "test",
                         "--probe", "test.rs", "--signature", "error", "--lang", "zh-TW", "--text")
            self.assertEqual(bad.returncode, 2)
            self.assertIn("--member 必須是工作區內的相對目錄", bad.stderr)

    def test_replay_text_is_opt_in_and_preserves_all_verdicts_and_exit_codes(self):
        def cli(*args):
            argv = ["replay.py", "before", "after", "--probe", "probe.rs", "--case",
                    "quota::test", "--signature", "expected", *args]
            out = io.StringIO()
            with mock.patch.object(sys, "argv", argv), redirect_stdout(out):
                status = replay.main()
            self.assertEqual(status, code)
            return out.getvalue()

        passed = {"outcome": "pass", "exit": 0}
        failed = {"outcome": "matching-failure", "exit": 101}
        other = {"outcome": "different-failure", "exit": 101}
        for before, after, label in (
            ([failed], [passed], "修正後測試通過"),
            ([passed], [passed], "未重現問題"),
            ([failed], [failed], "兩版皆出現"),
            ([passed], [failed], "只有新版"),
            ([passed, failed], [passed, passed], "各輪的結果不一致"),
            ([failed], [other], "證據不足"),
        ):
            verdict, code = replay.verdict(before, after)
            result = dict(package="crate", case="quota::test", verdict=verdict, before=before, after=after)
            with self.subTest(verdict=verdict), mock.patch.object(replay, "replay", return_value=(result, code)):
                default = cli()
                self.assertEqual(json.loads(default), result)
                self.assertEqual(default, cli("--lang", "zh-TW"))
                english = cli("--text")
                self.assertEqual(english, cli("--text", "--lang", "en"))
                self.assertIn("Before round 1", english)
                self.assertIn("After round 1", english)
                self.assertIn(verdict, english)
                zh = cli("--lang", "zh-TW", "--text")
                self.assertIn(label, zh)
                self.assertIn(verdict, zh)
                self.assertIn("quota::test", zh)
                self.assertIn(f"修正前 第 {len(before)} 輪", zh)
                self.assertIn(f"修正後 第 {len(after)} 輪", zh)
                self.assertIn(f"結束碼 {before[0]['exit']}", zh)
