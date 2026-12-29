"""Check the published skill directories as individual installable units."""
import json
from pathlib import Path
import re
import subprocess
import sys
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "skills"


class DistributionTests(unittest.TestCase):
    def test_marketplace_maps_one_to_one_to_skills_and_prompts(self):
        catalog = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        entries = catalog["plugins"]
        self.assertCountEqual((p["name"] for p in entries), (p.name for p in PACK.iterdir() if p.is_dir()))
        for plugin in entries:
            slug = plugin["name"]
            with self.subTest(slug=slug):
                self.assertRegex(slug, r"^[a-z0-9]+(-[a-z0-9]+)*$")
                self.assertEqual(plugin["skills"], [f"./skills/{slug}"])
                self.assertEqual(plugin["version"], catalog["metadata"]["version"])
                self.assertIn(f"(skills/{slug}/SKILL.md)", readme)
                self.assertIn(f"/plugin install {slug}", readme)
                folder = PACK / slug
                entry = (folder / "SKILL.md").read_text(encoding="utf-8")
                start, header, body = entry.split("---\n", 2)
                self.assertFalse(start)
                meta = yaml.safe_load(header)
                self.assertEqual(meta["name"], slug)
                self.assertTrue(0 < len(meta["description"]) <= 1024)
                self.assertTrue(body.strip())
                ui = yaml.safe_load((folder / "agents/openai.yaml").read_text(encoding="utf-8"))["interface"]
                self.assertIn("$" + slug, ui["default_prompt"])
                self.assertEqual(ui["short_description"], plugin["description"])
                for link in re.findall(r"\]\(([^)]+)\)", body):
                    if "://" not in link and not link.startswith("#"):
                        target = (folder / link.partition("#")[0]).resolve()
                        self.assertTrue(target.is_relative_to(folder))
                        self.assertTrue(target.is_file(), target)

    def test_entrypoints_show_help_from_an_unrelated_directory(self):
        scripts = list(PACK.glob("*/scripts/*.py"))
        self.assertTrue(scripts)
        for file in scripts:
            with self.subTest(file=file):
                proc = subprocess.run([sys.executable, "-I", file, "--help"], cwd=ROOT / "tests",
                                      stdin=subprocess.DEVNULL, capture_output=True, timeout=15)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn(b"--help", proc.stdout)

    def test_demo_reports_expected_synthetic_outcomes(self):
        raw = subprocess.check_output([sys.executable, ROOT / "demo.py", "--json"], timeout=60)
        data = json.loads(raw)
        self.assertEqual(data["repo-preflight"], ["crate", "front", "service"])
        self.assertEqual(data["cli-contract"], 3)
        self.assertEqual(data["cargo-plan"], ["basket"])
        self.assertEqual(data["test-delta"], {"fixed": 1, "unchanged": 2, "added": 1})
        self.assertEqual(data["eval-matrix"], {"pairs": 4, "baseline": 2, "candidate": 3, "delta": 1})
