"""Check the published skill directories as individual installable units."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "skills"
LANGUAGES = {"zh-TW": "README.md", "en": "README.en.md"}
CJK = re.compile(r"[\u4e00-\u9fff]")


class DistributionTests(unittest.TestCase):
    def check_links(self, path, root):
        source = path.read_text(encoding="utf-8")
        for link in re.findall(r"\]\(([^)]+)\)", source):
            if "://" in link or link.startswith("#"):
                continue
            name = link.partition("#")[0].partition(' "')[0]
            target = (path.parent / name).resolve()
            self.assertTrue(target.is_relative_to(root), (path, link))
            self.assertTrue(target.is_file(), (path, link))
        return source

    def test_marketplace_maps_one_to_one_to_skills_and_prompts(self):
        catalog = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
        readmes = {lang: self.check_links(ROOT / name, ROOT) for lang, name in LANGUAGES.items()}
        for path in ROOT.glob("UPGRADE*.md"):
            self.check_links(path, ROOT)
        entries = catalog["plugins"]
        self.assertCountEqual((p["name"] for p in entries), (p.name for p in PACK.iterdir() if p.is_dir()))
        for plugin in entries:
            slug = plugin["name"]
            with self.subTest(slug=slug):
                self.assertRegex(slug, r"^[a-z0-9]+(-[a-z0-9]+)*$")
                self.assertEqual(plugin["skills"], [f"./skills/{slug}"])
                self.assertEqual(plugin["version"], catalog["metadata"]["version"])
                folder = PACK / slug
                entry = self.check_links(folder / "SKILL.md", folder)
                start, header, body = entry.split("---\n", 2)
                self.assertFalse(start)
                meta = yaml.safe_load(header)
                self.assertEqual(meta["name"], slug)
                self.assertTrue(0 < len(meta["description"]) <= 1024)
                self.assertTrue(body.strip())
                ui = yaml.safe_load((folder / "agents/openai.yaml").read_text(encoding="utf-8"))["interface"]
                self.assertIn("$" + slug, ui["default_prompt"])
                self.assertEqual(ui["short_description"], plugin["description"])
                for field in (meta["description"], ui["display_name"], ui["short_description"],
                              ui["default_prompt"].replace("$" + slug, "")):
                    self.assertRegex(field, CJK)
                    self.assertRegex(field, r"[A-Za-z]{3,}")
                for lang, readme in readmes.items():
                    guide = f"GUIDE.{lang}.md"
                    other = "en" if lang == "zh-TW" else "zh-TW"
                    self.assertIn(f"(skills/{slug}/SKILL.md)", readme)
                    self.assertIn(f"/plugin install {slug}@{catalog['name']}", readme)
                    self.assertIn(f"(skills/{slug}/{guide})", readme)
                    self.assertIn(f"({guide})", body)
                    contents = self.check_links(folder / guide, folder)
                    self.assertIn("(SKILL.md)", contents)
                    self.assertIn(f"(GUIDE.{other}.md)", contents)
                    instructions = contents.split("(SKILL.md)", 1)[1].strip()
                    self.assertTrue(instructions)
                    if lang == "en":
                        self.assertNotRegex(instructions, CJK)
                    else:
                        self.assertRegex(instructions, CJK)

    def test_entrypoints_show_help_from_an_unrelated_directory(self):
        scripts = list(PACK.glob("*/scripts/*.py"))
        self.assertTrue(scripts)
        for file in scripts:
            for lang in LANGUAGES:
                with self.subTest(file=file, lang=lang):
                    proc = subprocess.run([sys.executable, "-I", file, "--lang", lang, "--help"],
                                          cwd=ROOT / "tests", stdin=subprocess.DEVNULL,
                                          capture_output=True, encoding="utf-8", timeout=15)
                    self.assertEqual(proc.returncode, 0, proc.stderr)
                    self.assertIn("--help", proc.stdout)
                    self.assertIn("--lang", proc.stdout)
                    self.assertEqual(bool(CJK.search(proc.stdout)), lang == "zh-TW")

    def test_demo_reports_expected_synthetic_outcomes(self):
        raw = subprocess.check_output([sys.executable, ROOT / "demo.py", "--json"], timeout=60)
        data = json.loads(raw)
        english = subprocess.check_output([sys.executable, ROOT / "demo.py", "--lang", "en", "--json"],
                                          timeout=60)
        self.assertEqual(json.loads(english), data)
        self.assertEqual(data["repo-preflight"], ["crate", "front", "service"])
        self.assertEqual(data["cli-contract"], 3)
        self.assertEqual(data["cargo-plan"], ["basket"])
        self.assertEqual(data["test-delta"], {"fixed": 1, "unchanged": 2, "added": 1})
        self.assertEqual(data["eval-matrix"], {"pairs": 4, "baseline": 2, "candidate": 3, "delta": 1})

    def test_readme_demo_output_matches_each_language(self):
        for lang, filename in LANGUAGES.items():
            with self.subTest(lang=lang):
                output = subprocess.check_output([sys.executable, ROOT / "demo.py", "--lang", lang],
                                                 timeout=60, encoding="utf-8")
                self.assertIn(output, (ROOT / filename).read_text(encoding="utf-8"))

    def test_translated_responses_reproduce_the_published_scores(self):
        folder = PACK / "eval-matrix"
        examples = folder / "examples"
        for lang in LANGUAGES:
            fixtures = examples / "en" if lang == "en" else examples
            with self.subTest(lang=lang), tempfile.TemporaryDirectory() as workdir:
                results = Path(workdir) / "graded.json"
                subprocess.run([sys.executable, folder / "scripts/matrix.py", "--lang", lang, "grade",
                                fixtures / "plan.json", fixtures / "responses.json", "--out", results],
                               cwd=workdir, check=True, capture_output=True, timeout=15)
                self.assertEqual(json.loads(results.read_bytes()), json.loads((fixtures / "runs.json").read_bytes()))
