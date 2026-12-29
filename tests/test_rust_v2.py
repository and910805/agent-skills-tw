"""Exercise both CLIs without requiring Cargo, crates or network access."""

import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


SKILLS = Path(__file__).resolve().parents[1] / "skills"
PLAN = SKILLS / "cargo-plan/scripts/cargo_plan.py"
REPLAY = SKILLS / "rust-regression/scripts/replay.py"
spec = importlib.util.spec_from_file_location("rust_replay", REPLAY)
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)


def write(path, contents):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(contents, encoding="utf-8")


def invoke(script, *args):
    return subprocess.run([sys.executable, "-B", str(script), *map(str, args)],
                          capture_output=True, encoding="utf-8", check=False)


class CargoPlanTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        write(self.root / "Cargo.toml", """
[workspace]
members = ["crates/*"]
exclude = ["crates/skip"]
[workspace.dependencies]
renamed = { package = "core-api", path = "libs/core" }
""")
        # The core package is an implicit member. The dev edge creates a cycle.
        write(self.root / "libs/core/Cargo.toml", """
[package]
name = "core-api"
[dev-dependencies]
cli = { path = "../../crates/cli" }
""")
        write(self.root / "crates/bridge/Cargo.toml", """
[package]
name = "bridge"
[target.'cfg(unix)'.build-dependencies]
renamed.workspace = true
""")
        write(self.root / "crates/cli/Cargo.toml", """
[package]
name = "cli"
autotests = false
[dependencies]
bridge = { path = "../bridge", optional = true }
[[test]]
name = "contract"
path = "spec/contract.rs"
""")
        write(self.root / "crates/other/Cargo.toml", '[package]\nname = "other"')
        write(self.root / "crates/skip/Cargo.toml", "invalid TOML")
        write(self.root / "libs/core/tests/decode.rs", "")
        write(self.root / "libs/core/tests/roundtrip/main.rs", "")
        write(self.root / "crates/cli/tests/disabled.rs", "")

    def plan(self, *args):
        run = invoke(PLAN, self.root, "--json", *args)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_aliases_target_edges_implicit_members_and_cycles(self):
        result = self.plan("-p", "core-api")
        checks = result["checks"]
        self.assertEqual([(item["package"], item["distance"]) for item in checks],
                         [("core-api", 0), ("bridge", 1), ("cli", 2)])
        self.assertEqual(checks[0]["integration_tests"], ["decode", "roundtrip"])
        self.assertEqual(checks[-1]["integration_tests"], ["contract"])
        self.assertIn("Cargo.lock", result["warnings"][0])
        self.assertFalse((self.root / "Cargo.lock").exists())
        self.assertFalse((self.root / "target").exists())

    def test_changed_paths_can_include_removed_files(self):
        checks = self.plan("--changed", "libs/core/src/gone.rs",
                           "--changed", "crates/other/README.md")["checks"]
        self.assertEqual([i["package"] for i in checks if i["distance"] == 0],
                         ["core-api", "other"])

    def test_shared_change_includes_all_members(self):
        result = self.plan("--changed", "Cargo.lock")
        self.assertEqual(len(result["checks"]), 4)
        self.assertTrue(all(i["distance"] == 0 for i in result["checks"]))

    def test_root_package_dot_and_nested_member(self):
        write(self.root / "Cargo.toml", """
[package]
name = "outer"
[workspace]
members = [".", "crates/other"]
""")
        checks = self.plan("--changed", "crates/other/src/main.rs")["checks"]
        self.assertEqual([i["package"] for i in checks], ["other"])

    def test_invalid_selection_never_falls_back_to_all(self):
        for args in [("-p", "missing"), ("--changed", "../outside"),
                     ("-p", "cli", "--changed", "Cargo.toml")]:
            with self.subTest(args=args):
                run = invoke(PLAN, self.root, *args)
                self.assertEqual(run.returncode, 2)
                self.assertNotIn("Traceback", run.stderr)
                self.assertNotIn("cargo test", run.stdout)

    def test_target_footprint_is_opt_in_and_read_only(self):
        write(self.root / "target/debug/deps/a", "123")
        write(self.root / "target/debug/incremental/test/b", "12345")
        write(self.root / "target/release/c", "x")
        self.assertNotIn("target", self.plan())
        measured = self.plan("--footprint")["target"]
        self.assertEqual(measured, {
            "bytes": 9, "unreadable": 0,
            "by_directory": {"debug/deps": 3, "debug/incremental": 5, "release": 1},
        })
        self.assertEqual((self.root / "target/debug/deps/a").read_bytes(), b"123")


CASE = "limits::reject_empty"
SIGNATURE = "empty request accepted"
RED = f"""
running 1 test
test {CASE} ... FAILED

failures:

---- {CASE} stdout ----
thread '{CASE}' panicked at tests/probe.rs:4:5:
{SIGNATURE}

failures:
    {CASE}

test result: FAILED. 0 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out
"""
GREEN = f"""
running 1 test
test {CASE} ... ok

test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out
"""


class ReplayTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        for label in ("before", "after"):
            write(base / label / "crates/api/Cargo.toml", '[package]\nname = "api"')
            write(base / label / "marker", label)
            write(base / label / ".git/config", "not copied")
            write(base / label / "target/binary", "not copied")
        write(base / "probe.rs", "// same file in each copy")
        self.args = argparse.Namespace(
            before=base / "before", after=base / "after", probe=base / "probe.rs",
            member=Path("crates/api"), case=CASE, signature=SIGNATURE, repeat=2,
        )

    def test_exact_case_and_isolated_fresh_copies(self):
        folders = []

        def fake_cargo(cmd, cwd, env, **kwargs):
            self.assertEqual(cmd[:8], ["cargo", "test", "--offline", "--locked", "-p",
                                       "api", "--test", replay.TARGET])
            self.assertEqual(cmd[8:11], ["--", CASE, "--exact"])
            self.assertEqual(Path(env["CARGO_TARGET_DIR"]), cwd.parent / "build")
            self.assertFalse((cwd / ".git").exists())
            self.assertFalse((cwd / "target").exists())
            self.assertEqual((cwd / self.args.member / "tests" / (replay.TARGET + ".rs"))
                             .read_bytes(), self.args.probe.read_bytes())
            marker = (cwd / "marker").read_text()
            write(cwd / "marker", "altered")
            folders.append(cwd)
            status, log = {"before": (101, RED), "after": (0, GREEN)}[marker]
            return subprocess.CompletedProcess(cmd, status, log)

        with mock.patch.object(replay.subprocess, "run", side_effect=fake_cargo):
            result, code = replay.replay(self.args)
        self.assertEqual((result["verdict"], code), ("regression-covered", 0))
        self.assertEqual(len(set(folders)), 4)
        self.assertFalse(any(folder.exists() for folder in folders))
        for source in (self.args.before, self.args.after):
            self.assertEqual((source / "marker").read_text(), source.name)
            self.assertFalse((source / self.args.member / "tests").exists())

    def test_compiler_output_ignored_and_filtered_tests_are_not_evidence(self):
        for status, log in [
            (101, f"error: {SIGNATURE}"),
            (0, "running 0 tests\ntest result: ok. 0 passed; 0 failed;"),
            (0, GREEN.replace("... ok", "... ignored")),
            (0, GREEN.replace(CASE, "other")),
            (101, GREEN),
        ]:
            with self.subTest(log=log):
                self.assertNotIn(replay.classify(status, log, CASE, SIGNATURE),
                                 {"pass", "matching-failure"})
        other = SIGNATURE + "\n" + RED.replace(SIGNATURE, "unrelated panic")
        self.assertEqual(replay.classify(101, other, CASE, SIGNATURE), "different-failure")

    def test_unstable_and_non_reproducing_results_are_distinct(self):
        fail, ok = {"outcome": "matching-failure"}, {"outcome": "pass"}
        self.assertEqual(replay.verdict([fail, ok], [ok]), ("unstable", 1))
        self.assertEqual(replay.verdict([ok], [ok]), ("not-reproduced", 1))
        self.assertEqual(replay.verdict([fail], [fail]), ("still-failing", 1))
        self.assertEqual(replay.verdict([ok], [fail]), ("new-failure", 1))
        self.assertEqual(replay.verdict([fail], [{"outcome": "no-single-test"}]),
                         ("inconclusive", 2))

    def test_reject_out_of_tree_member_and_existing_target(self):
        with mock.patch.object(replay.subprocess, "run") as run:
            self.args.member = Path("../escape")
            with self.assertRaises(ValueError):
                replay.replay(self.args)
            self.args.member = Path("crates/api")
            original = self.args.before / self.args.member / "tests" / (replay.TARGET + ".rs")
            write(original, "existing")
            with self.assertRaises(FileExistsError):
                replay.replay(self.args)
            self.assertEqual(original.read_text(), "existing")
            run.assert_not_called()

    def test_reject_scratch_under_source_before_copying(self):
        inside = self.args.before / "temp"
        with mock.patch.object(replay.tempfile, "gettempdir", return_value=str(inside)):
            with self.assertRaisesRegex(ValueError, "outside both source trees"):
                replay.replay(self.args)
        self.assertFalse(inside.exists())

    def test_cli_usage_without_cargo(self):
        for script in (PLAN, REPLAY):
            self.assertEqual(invoke(script, "--help").returncode, 0)
        run = invoke(REPLAY, self.args.before, self.args.after, "--probe", self.args.probe,
                     "--case", CASE, "--signature", SIGNATURE, "--member", "../escape")
        self.assertEqual(run.returncode, 2)
        self.assertIn("--member must be", run.stderr)


if __name__ == "__main__":
    unittest.main()
