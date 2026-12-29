"""Run the installed-style preflight CLI in disposable projects."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PREFLIGHT = Path(__file__).resolve().parents[1] / "skills/repo-preflight/scripts/preflight.py"


class PreflightTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "專案 demo"
        self.root.mkdir()

    def plan(self, files):
        for name, contents in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(contents, encoding="utf-8")
        result = subprocess.run([sys.executable, PREFLIGHT, self.root, "--json"],
                                text=True, capture_output=True, check=True, timeout=15)
        data = json.loads(result.stdout)
        for check in data["checks"]:
            self.assertTrue(check["source"])
        return [check["command"] for check in data["checks"]], data["warnings"]

    def test_project_code_is_never_executed(self):
        sentinel = self.root / "ran"
        side_effect = f"open({str(sentinel)!r}, 'w').close()"
        checks, warnings = self.plan({
            "package.json": json.dumps({"scripts": {"lint": side_effect, "deploy": "publish"}}),
            "pnpm-lock.yaml": "",
            "tests/test_app.py": f"from unittest import TestCase\n{side_effect}\n",
            "subproject/go.mod": "module example.org/demo",
        })
        self.assertFalse(sentinel.exists())
        self.assertEqual(checks, ["pnpm run lint", "python -m unittest discover -s tests -v"])
        self.assertEqual(warnings, [])

    def test_ambiguous_locks(self):
        checks, warnings = self.plan({
            "package.json": '{"scripts":{"test":"jest"}}',
            "pnpm-lock.yaml": "", "yarn.lock": "",
        })
        self.assertEqual(checks, [])
        self.assertTrue(warnings)

    def test_declared_manager_takes_priority(self):
        checks, warnings = self.plan({
            "package.json": json.dumps({"packageManager": "yarn@4", "scripts": {
                "test": "jest", "lint": "", "test && echo hi": "bad"}}),
            "package-lock.json": "{}",
        })
        self.assertEqual(checks, ["yarn run test"])
        self.assertTrue(warnings)

    def test_malformed_manifest_does_not_hide_other_projects(self):
        checks, warnings = self.plan({
            "package.json": "[", "pyproject.toml": "[tool.pytest.ini_options]\n[tool.ruff]\n",
            "tests/test_app.py": "import pytest", "go.mod": "module example.org/demo",
        })
        self.assertEqual(checks, ["python -m ruff check .", "python -m pytest", "go test ./..."])
        self.assertTrue(any("package.json" in w for w in warnings))

    def test_cargo_scoped_to_package(self):
        checks, _ = self.plan({"Cargo.toml": '[package]\nname="demo-crate"\n[workspace]'})
        self.assertEqual(checks, ["cargo check -p demo-crate", "cargo test -p demo-crate"])

    def test_no_workspace_wide_or_untrusted_commands(self):
        for cargo in ('[workspace]', '[package]\nname="demo && run"'):
            with self.subTest(cargo=cargo):
                checks, warnings = self.plan({"Cargo.toml": cargo})
                self.assertFalse(checks)
                self.assertTrue(warnings)

    def test_default_test_script_skipped(self):
        checks, warnings = self.plan({
            "package.json": json.dumps({"scripts": {"test": 'echo "Error: no test specified" && exit 1'}})
        })
        self.assertFalse(checks)
        self.assertTrue(warnings)

    def test_missing_path_is_usage_error(self):
        result = subprocess.run([sys.executable, PREFLIGHT, self.root / "absent"],
                                text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 2)
        self.assertFalse(result.stdout)

    def test_monorepo_inherits_lock_and_honors_depth_and_exclusions(self):
        self.plan({"pnpm-lock.yaml": "", "apps/web/package.json": '{"scripts":{"test":"vitest"}}',
                   "apps/api/go.mod": "module example.org/api", "target/go.mod": "generated",
                   "node_modules/lib/package.json": "{}", "apps/api/example/go.mod": "deeper"})
        result = subprocess.run([sys.executable, PREFLIGHT, self.root, "--depth", "2", "--json"],
                                capture_output=True, check=True, timeout=15)
        projects = json.loads(result.stdout)["projects"]
        self.assertEqual([p["directory"] for p in projects], ["apps/api", "apps/web"])
        self.assertEqual(projects[1]["checks"][0]["command"], "pnpm run test")
        self.assertTrue(projects[1]["warnings"])

    def test_local_lock_overrides_parent(self):
        self.plan({"yarn.lock": "", "pkg/package-lock.json": "{}",
                   "pkg/package.json": '{"scripts":{"typecheck":"tsc"}}'})
        result = subprocess.run([sys.executable, PREFLIGHT, self.root, "--depth", "1", "--json"],
                                capture_output=True, check=True, timeout=15)
        projects = json.loads(result.stdout)["projects"]
        self.assertEqual(projects[0]["checks"][0]["command"], "npm run typecheck")
