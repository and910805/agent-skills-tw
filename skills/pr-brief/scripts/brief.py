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


def collect(args, *, zh=False):
    root = Path(git(args.repo, "rev-parse", "--show-toplevel").rstrip("\r\n"))
    result = {"scope": "staged", "warnings": []}
    if args.base is not None:
        def commit(name):
            return git(root, "rev-parse", "--verify", "--end-of-options", name + "^{commit}").strip()

        tip, base = commit("HEAD"), commit(args.base)
        common = git(root, "merge-base", "--all", base, tip).splitlines()
        if len(common) != 1:
            raise ValueError("必須恰好有一個合併基準，請指定更明確的基準提交。" if zh else
                             "Need one merge base. Supply a more specific base commit.")
        refs = [common[0], tip]
        result.update(scope="branch", head=tip, merge_base=common[0], base=base)
        if git(root, "status", "--porcelain", "-z"):
            result["warnings"].append("已排除未提交的變更，本機測試結果可能不同。" if zh else
                                      "Uncommitted files are excluded. Local test results may differ.")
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
        result["warnings"].append("仍有尚未合併的路徑，請先處理衝突再進行審查。" if zh else
                                  "Unmerged paths need attention before review.")
    if not files:
        result["warnings"].append("所選範圍內沒有變更。" if zh else "The selected scope has no changes.")
    return {**result, "file_count": len(files), "files": files}


def render(report, limit, *, zh=False):
    scopes = {"staged": "暫存區", "working": "工作目錄與暫存區", "branch": "分支"}
    areas = {"tests": "測試", "docs": "文件", "ci": "CI", "dependencies": "相依套件", "other": "其他"}
    if zh:
        print(f"## Git · {scopes[report['scope']]} · {report['file_count']} 個檔案")
    else:
        print(f"## Git · {report['scope']} · {report['file_count']} files")
    if "head" in report:
        label = "比較範圍：" if zh else "Range: "
        print(f"{label}{report['merge_base'][:12]}..{report['head'][:12]}")
    for warning in report["warnings"]:
        print(f"- {warning}")
    print()
    for item in report["files"][:limit]:
        names = [item["from"], item["path"]] if "from" in item else [item["path"]]
        path = " → ".join(json.dumps(n, ensure_ascii=False) for n in names)
        area = areas[item["area"]] if zh else item["area"]
        width = 12 if area.isascii() else 12 - len(area)
        print(f"    {item['status']}  {area:<{width}} {path}")
    if report["file_count"] > limit:
        print(f"\n僅列出前 {limit} 個檔案。使用 --json 查看完整清單。" if zh else
              f"\nShowing {limit} files. Use --json for the full list.")


def limit_zh_tw(value):
    try:
        return int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("請輸入正整數。") from None


def main():
    # Read the language before argparse handles --help.
    language = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    option = language.add_argument("--lang", choices=("en", "zh-TW"), default="en")
    zh = language.parse_known_args()[0].lang == "zh-TW"
    if zh:
        sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    option.help = "顯示語言（預設為英文）" if zh else "display language (default: en)"
    parser = argparse.ArgumentParser(parents=[language], add_help=not zh, description=(
        "整理本機 Git 變更，不輸出修補檔、提交訊息或檔案內容。" if zh else __doc__))
    if zh:
        parser.add_argument("-h", "--help", action="help", help="顯示說明後結束")
    parser.add_argument("--repo", type=Path, default=Path.cwd(),
                        help="儲存庫或其子目錄" if zh else "repository or subdirectory")
    area = parser.add_mutually_exclusive_group(required=True)
    area.add_argument("--base", help="比較共同祖先與 HEAD，排除未提交的修改" if zh else
                      "compare the merge base with HEAD, excluding local edits")
    area.add_argument("--working", action="store_true",
                      help="列出相對於 HEAD 的所有本機變更，包含未追蹤檔案" if zh else
                           "all local changes against HEAD, including untracked")
    area.add_argument("--staged", action="store_true",
                      help="只列出已暫存的變更" if zh else "only changes selected for commit")
    limit = limit_zh_tw if zh and "--json" not in sys.argv[1:] else int
    parser.add_argument("--limit", type=limit, default=40,
                        help="文字輸出最多列出的檔案數" if zh else "maximum files shown in text output")
    parser.add_argument("--json", action="store_true",
                        help="以 JSON 輸出所有路徑" if zh else "return every path as JSON")
    args = parser.parse_args()
    zh = zh and not args.json
    if args.limit < 1:
        parser.error("--limit 必須是正整數" if zh else "--limit must be positive")
    try:
        data = collect(args, zh=zh)
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        parser.error(f"無法取得 Git 變更：{exc}" if zh else str(exc))
    if args.json:
        print(json.dumps(data, indent=2))
    else:
        render(data, args.limit, zh=zh)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    main()
