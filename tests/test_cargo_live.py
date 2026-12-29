"""Exercise the replay workflow against Cargo and a tiny local crate with no dependencies."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

REPLAY = Path(__file__).resolve().parents[1] / "skills/rust-regression/scripts/replay.py"


@unittest.skipUnless(shutil.which("cargo") and shutil.which("rustc"), "requires the Rust toolchain")
class LiveReplay(unittest.TestCase):
    def test_bug_and_repair(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for snapshot, condition in [("before", "n <= 8"), ("after", "n > 0 && n <= 8")]:
                tree = root / snapshot
                (tree / "src").mkdir(parents=True)
                (tree / "Cargo.toml").write_text(
                    '[package]\nname="checkout_demo"\nversion="0.1.0"\nedition="2021"\n',
                    encoding="utf-8",
                )
                (tree / "src/lib.rs").write_text(
                    "pub fn accept(n: usize) -> bool { " + condition + " }\n", encoding="utf-8"
                )
                subprocess.run(["cargo", "generate-lockfile", "--offline"], cwd=tree,
                               timeout=45, check=True, capture_output=True)
            (root / "probe.rs").write_text(
                '#[test]\nfn reject_empty() { assert!(!checkout_demo::accept(0), "empty request accepted"); }\n',
                encoding="utf-8",
            )
            cmd = [sys.executable, REPLAY, "before", "after", "--probe", "probe.rs", "--case",
                   "reject_empty", "--signature", "empty request accepted", "--repeat", "1"]
            proc = subprocess.run(cmd, cwd=root, capture_output=True, timeout=120)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            report = json.loads(proc.stdout)
            self.assertEqual(report["verdict"], "regression-covered")
            self.assertEqual(report["before"][0]["outcome"], "matching-failure")
            self.assertEqual(report["after"][0]["outcome"], "pass")
            for folder in (root / "before", root / "after"):
                self.assertFalse((folder / "tests").exists())
                self.assertFalse((folder / "target").exists())
