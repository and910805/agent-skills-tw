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


def tour():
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
    matrix = example("eval-matrix", "matrix.py", "compare", "examples/plan.json", "examples/runs.json")
    return {
        "repo-preflight": [p["directory"] for p in projects["projects"]],
        "cargo-plan": [p["package"] for p in cargo["checks"]],
        "cli-contract": sum(row["ok"] for row in contract["cases"]),
        "test-delta": delta["totals"],
        "eval-matrix": matrix["passed"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    data = tour()
    if args.json:
        print(json.dumps(data, indent=2))
        return
    sys.stdout.reconfigure(encoding="utf-8")
    print("Agent Skills TW   ·   本機示範，使用合成資料")
    print("  專案目錄    " + "、".join(data["repo-preflight"]))
    print("  受影響套件  " + "、".join(data["cargo-plan"]))
    print(f"  CLI 測試    {data['cli-contract']} 項通過")
    tests = data["test-delta"]
    print(f"  測試差異    修復 {tests['fixed']} 項，新增 {tests['added']} 項")
    scores = data["eval-matrix"]
    print(f"  配對評測    基準版 {scores['baseline']}/{scores['pairs']}，候選版 {scores['candidate']}/{scores['pairs']}")


if __name__ == "__main__":
    main()
