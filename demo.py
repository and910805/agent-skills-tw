"""A guided local tour of Agent Skills TW. Uses only bundled examples and Python 3.11+."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

SKILLS = Path(__file__).resolve().parent / "skills"


def example(skill, script, *args):
    cmd = [sys.executable, SKILLS / skill / "scripts" / script, *args, "--json"]
    proc = subprocess.run(cmd, cwd=SKILLS / skill, capture_output=True, timeout=30)
    if proc.returncode:
        raise RuntimeError(f"{skill} exited {proc.returncode}: {(proc.stderr or proc.stdout)[:300]!r}")
    return json.loads(proc.stdout)


def tour(lang="zh-TW"):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        for name, contents in {
            "front/package.json": '{"packageManager":"pnpm@10","scripts":{"test":"vitest"}}',
            "service/go.mod": "module example.org/sample\n",
            "crate/Cargo.toml": '[package]\nname="basket"\nversion="0.1.0"\n',
        }.items():
            path = root / name
            path.parent.mkdir()
            path.write_text(contents, encoding="utf-8")
        projects = example("repo-preflight", "preflight.py", root, "--depth", "1")
        cargo = example("cargo-plan", "cargo_plan.py", root / "crate", "--changed", "src/lib.rs")
    contract = example("cli-contract", "contract.py", "--suite", "examples/suite.json")
    delta = example("test-delta", "delta.py", "examples/before.xml", "examples/after.xml")
    records = Path("examples/en" if lang == "en" else "examples")
    matrix = example("eval-matrix", "matrix.py", "compare", records / "plan.json", records / "runs.json")
    return {
        "repo-preflight": [p["directory"] for p in projects["projects"]],
        "cargo-plan": [p["package"] for p in cargo["checks"]],
        "cli-contract": sum(row["ok"] for row in contract["cases"]),
        "test-delta": delta["totals"],
        "eval-matrix": matrix["passed"],
    }


def main():
    language = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    option = language.add_argument("--lang", choices=("en", "zh-TW"), default="zh-TW")
    zh = language.parse_known_args()[0].lang == "zh-TW"
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    option.help = "顯示語言（預設繁體中文）" if zh else "display language (default: zh-TW)"
    parser = argparse.ArgumentParser(parents=[language], add_help=not zh, allow_abbrev=False,
                                     description="用隨附的合成資料試跑五個本機工具。" if zh else __doc__)
    if zh:
        parser.add_argument("-h", "--help", action="help", help="顯示說明後結束")
    parser.add_argument("--json", action="store_true", help="輸出 JSON" if zh else "print JSON")
    args = parser.parse_args()
    data = tour(args.lang)
    if args.json:
        print(json.dumps(data, indent=2))
        return
    tests, scores = data["test-delta"], data["eval-matrix"]
    if not zh:
        print("Agent Skills TW   ·   Local demo with synthetic data")
        print("  Project directories   " + ", ".join(data["repo-preflight"]))
        print("  Affected crates       " + ", ".join(data["cargo-plan"]))
        print(f"  CLI tests             {data['cli-contract']} passed")
        print(f"  Test changes          {tests['fixed']} fixed, {tests['added']} added")
        print(f"  Paired evaluation     baseline {scores['baseline']}/{scores['pairs']}, "
              f"candidate {scores['candidate']}/{scores['pairs']}")
        return
    print("Agent Skills TW   ·   本機示範，使用合成資料")
    print("  專案目錄    " + "、".join(data["repo-preflight"]))
    print("  受影響套件  " + "、".join(data["cargo-plan"]))
    print(f"  CLI 測試    {data['cli-contract']} 項通過")
    print(f"  測試差異    修復 {tests['fixed']} 項，新增 {tests['added']} 項")
    print(f"  配對評測    基準版 {scores['baseline']}/{scores['pairs']}，候選版 {scores['candidate']}/{scores['pairs']}")


if __name__ == "__main__":
    main()
