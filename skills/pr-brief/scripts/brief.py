#!/usr/bin/env python3
"""Describe the local Git change set without exporting patches, messages or file contents."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def git(root, *args):
    result = subprocess.run(
        ["git", "--no-optional-locks", "-C", str(root), *args],
        stdin=subprocess.DEVNULL, capture_output=True, timeout=30,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1"},
    )
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace").strip() or f"git {args[0]} failed")
    return result.stdout.decode("utf-8", errors="surrogateescape")


def category(name):
    parts = name.lower().split("/")
    file = parts[-1]
    if set(parts) & {"test", "tests", "__tests__", "spec"} or (
        file.startswith("test_") or ".test." in file or ".spec." in file or file.endswith("_test.go")
    ):
        return "tests"
    if file.endswith((".md", ".mdx", ".rst")) or parts[0] == "docs":
        return "docs"
    if parts[0] == ".github" or file in {"jenkinsfile", ".gitlab-ci.yml"}:
        return "ci"
    if file in {"cargo.toml", "package.json", "pyproject.toml", "go.mod", "go.sum",
                "package-lock.json", "pnpm-lock.yaml"} or file.endswith(".lock"):
        return "dependencies"
    return "other"


def changed_files(root, refs):
    raw = git(root, "diff", "--no-ext-diff", "--no-textconv", "--name-status",
              "--find-renames", "-z", *refs, "--")
    fields = iter(raw.rstrip("\0").split("\0") if raw else [])
    for status in fields:
        first = next(fields)
        change = {"status": status[0]}
        if status.startswith(("R", "C")):
            change["from"] = first
            first = next(fields)
        yield {**change, "path": first, "area": category(first)}


def collect(args):
    root = Path(git(args.repo, "rev-parse", "--show-toplevel").rstrip("\r\n"))
    result = {"scope": "staged", "warnings": []}
    if args.base is not None:
        def commit(name):
            return git(root, "rev-parse", "--verify", "--end-of-options", name + "^{commit}").strip()

        tip, base = commit("HEAD"), commit(args.base)
        common = git(root, "merge-base", "--all", base, tip).splitlines()
        if len(common) != 1:
            raise ValueError("Need one merge base. Supply a more specific base commit.")
        refs = [common[0], tip]
        result.update(scope="branch", head=tip, merge_base=common[0], base=base)
        if git(root, "status", "--porcelain", "-z"):
            result["warnings"].append("Uncommitted files are excluded. Local test results may differ.")
    elif args.working:
        result["scope"] = "working"
        refs = ["HEAD"]
    else:
        refs = ["--cached"]

    files = list(changed_files(root, refs))
    if args.working:
        others = git(root, "ls-files", "--others", "--exclude-standard", "-z")
        files.extend({"status": "?", "path": name, "area": category(name)}
                     for name in others.split("\0") if name)
    if any(row["status"] == "U" for row in files):
        result["warnings"].append("Unmerged paths need attention before review.")
    if not files:
        result["warnings"].append("The selected scope has no changes.")
    return {**result, "file_count": len(files), "files": files}


def render(report, limit):
    print(f"## Git · {report['scope']} · {report['file_count']} files")
    if "head" in report:
        print(f"Range: {report['merge_base'][:12]}..{report['head'][:12]}")
    for warning in report["warnings"]:
        print(f"- {warning}")
    print()
    for item in report["files"][:limit]:
        names = [item["from"], item["path"]] if "from" in item else [item["path"]]
        path = " → ".join(json.dumps(n, ensure_ascii=False) for n in names)
        print(f"    {item['status']}  {item['area']:<12} {path}")
    if report["file_count"] > limit:
        print(f"\nShowing {limit} files. Use --json for the full list.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="repository or subdirectory")
    area = parser.add_mutually_exclusive_group(required=True)
    area.add_argument("--base", help="compare the merge base with HEAD, excluding local edits")
    area.add_argument("--working", action="store_true", help="all local changes against HEAD, including untracked")
    area.add_argument("--staged", action="store_true", help="only changes selected for commit")
    parser.add_argument("--limit", type=int, default=40, help="maximum files shown in text output")
    parser.add_argument("--json", action="store_true", help="return every path as JSON")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
    try:
        data = collect(args)
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(data, indent=2))
    else:
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
        render(data, args.limit)


if __name__ == "__main__":
    main()
