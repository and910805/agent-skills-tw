"""Exercise the Bash helpers with disposable checkouts and synthetic Cargo caches."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

SKILLS = Path(__file__).resolve().parents[1] / "skills"
PROVE = SKILLS / "rust-guardrails/scripts/prove-guard.sh"
SWEEP = SKILLS / "rust-dev/scripts/sweep-units.sh"


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux Bash helpers")
class GuardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.repo = root / "my repo"
        self.cwd = self.repo / "sub folder"
        self.cwd.mkdir(parents=True)
        self.tmp = root / "temporary files"
        self.tmp.mkdir()
        self.env = dict(os.environ, TMPDIR=str(self.tmp), GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_CONFIG_NOSYSTEM="1", CARGO_TARGET_DIR=str(root / "external"))
        self.git("init", "-q")
        self.code = self.cwd / "lib.rs"
        for state in ("bad", "good"):
            self.code.write_text(state + "\n")
            self.git("add", ".")
            self.git("-c", "user.name=fixture", "-c", "user.email=fixture@example.com",
                     "commit", "-qm", state)

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, text=True, env=self.env)

    def prove(self, mistake, command, expected_code):
        result = subprocess.run(["bash", PROVE, mistake, "caught mistake", "--", "bash", "-c",
                                 command], cwd=self.cwd, capture_output=True, env=self.env,
                                text=True, timeout=15)
        self.assertEqual(result.returncode, expected_code, result.stdout + result.stderr)
        self.assertEqual(list(self.tmp.iterdir()), [])
        return result.stdout

    def test_fix_commit_runs_in_subdir_and_preserves_dirty_index(self):
        self.code.write_text("staged\n")
        self.git("add", ".")
        self.code.write_text("unstaged\n")
        output = self.prove("HEAD", """
            test "$CARGO_TARGET_DIR" = "$(git rev-parse --show-toplevel)/target" || exit 4
            touch generated
            grep -qx good lib.rs || { echo "caught mistake" >&2; exit 1; }
        """, 0)
        self.assertIn("PROVEN", output)
        self.assertEqual(self.code.read_text(), "unstaged\n")
        self.assertEqual(self.git("show", ":sub folder/lib.rs"), "staged\n")
        self.assertFalse((self.cwd / "generated").exists())

    def test_relative_patch_and_failure_cleanup(self):
        patch = self.cwd / "mistake file.patch"
        patch.write_text(self.git("diff", "HEAD", "HEAD~1"))
        self.prove(patch.name, 'grep -qx good lib.rs || { echo "caught mistake"; exit 1; }', 0)
        self.prove(patch.name, "true", 1)
        self.prove(patch.name, "false", 1)
        self.prove(patch.name, "echo changed > lib.rs", 2)
        patch.write_text("invalid patch\n")
        self.prove(patch.name, "true", 2)
        self.assertEqual(self.code.read_text(), "good\n")


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux Bash helpers")
class SweepTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.target = Path(temp.name) / "build cache"
        self.target.mkdir()
        self.tag = self.target / "CACHEDIR.TAG"
        self.tag.write_text("Signature: 8a477f597d28d172789f06886806bc55\n")

    def unit(self, package_path, digest="0123456789abcdef"):
        path = self.target / package_path / digest
        fp = path / "fingerprint"
        fp.mkdir(parents=True)
        marker = fp / "lib-hash"
        marker.touch()
        old = time.time() - 30 * 86400
        os.utime(marker, (old, old))
        return path

    def sweep(self, *args, status=0):
        result = subprocess.run(["bash", SWEEP, *args, self.target], text=True,
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        return result.stdout

    def test_dry_run_and_scoped_deletion(self):
        stale = self.unit("debug/build/old")
        cross = self.unit("wasm32-unknown-unknown/release/build/old")
        active = self.unit("debug/build/fresh")
        (active / "fingerprint/recent").touch()
        read = self.unit("debug/build/read")
        marker = read / "fingerprint/lib-hash"
        os.utime(marker, (time.time(), marker.stat().st_mtime))
        empty = self.unit("debug/build/empty")
        (empty / "fingerprint/lib-hash").unlink()
        nested = self.unit("debug/build/other/outputs/share")
        unrelated = self.unit("debug/build/other", "documentation")
        external = self.unit("../external/build/old")
        (self.target / "link").symlink_to(external.parents[2], target_is_directory=True)
        self.assertIn("would remove 2", self.sweep())
        self.assertTrue(stale.exists() and cross.exists())
        self.assertIn("removed 2", self.sweep("--delete"))
        self.assertFalse(stale.exists() or cross.exists())
        for path in (active, read, empty, nested, unrelated, external):
            self.assertTrue(path.exists(), path)

    def test_rejects_bad_cutoffs_and_invalid_target(self):
        stale = self.unit("debug/build/old")
        for days in ("0", "-1", "nan"):
            self.sweep("--delete", "--days", days, status=2)
        real = self.target
        self.target = real.parent / "alias"
        self.target.symlink_to(real, target_is_directory=True)
        self.sweep("--delete", status=2)
        self.target = real
        self.tag.write_text("not a cache\n")
        self.sweep("--delete", status=2)
        self.tag.unlink()
        self.sweep("--delete", status=2)
        self.assertTrue(stale.exists())
