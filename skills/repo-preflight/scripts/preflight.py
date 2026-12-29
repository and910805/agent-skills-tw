#!/usr/bin/env python3
"""Plan checks for one project or a multi-package tree without executing project code."""
import argparse
import ast
from collections import deque
import json
import re
import stat
import sys
import tomllib
from pathlib import Path

LOCKS = {
    "package-lock.json": "npm", "npm-shrinkwrap.json": "npm",
    "pnpm-lock.yaml": "pnpm", "yarn.lock": "yarn", "bun.lock": "bun", "bun.lockb": "bun",
}
NODE_CHECKS = ("lint", "format:check", "typecheck", "type-check", "test:unit", "test", "check")
MARKERS = ("package.json", "Cargo.toml", "go.mod", "pyproject.toml", "pytest.ini",
           "pytest.toml", ".pytest.ini", ".pytest.toml", "ruff.toml", ".ruff.toml", "mypy.ini", ".mypy.ini")
SKIP = {"node_modules", "dist", "build", "coverage", "out", "target", "venv", "vendor", "__pycache__"}


def plain_directory(path):
    # On Windows a junction may look like a normal directory to is_symlink().
    info = path.lstat()
    return stat.S_ISDIR(info.st_mode) and not (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def test_frameworks(path):
    """Use imports as hints without importing the test module itself."""
    try:
        tree = ast.parse(path.read_bytes())
    except (OSError, SyntaxError, ValueError, RecursionError):
        return set()
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        if isinstance(node, ast.ImportFrom) and node.module and not node.level:
            modules.add(node.module.split(".")[0])
    return modules & {"unittest", "pytest"}


def plan(root, inherited=(), *, zh=False):
    checks, warnings = [], []

    def warn(en, tw):
        warnings.append(tw if zh else en)

    def exists(name):
        path = root / name
        return not path.is_symlink() and path.is_file()

    def read(name, parse):
        try:
            raw = (root / name).read_text(encoding="utf-8-sig")
            data = parse(raw)
            if not isinstance(data, dict):
                raise ValueError("expected an object")
            return data
        except (OSError, ValueError, RecursionError):
            warn(f"Cannot read or parse {name}. Check the file before running commands.",
                 f"無法讀取或解析 {name}。執行指令前請先檢查檔案。")
            return None

    def add(command, source):
        checks.append({"command": command, "source": source})

    if exists("package.json"):
        package = read("package.json", json.loads)
        if package is not None:
            managers = {manager for name, manager in LOCKS.items() if exists(name)}
            declared = str(package.get("packageManager", "")).split("@", 1)[0]
            if not managers and not declared and inherited:
                managers = set(inherited)
                warn("Using an ancestor lockfile. Confirm workspace membership.",
                     "沿用上層目錄的鎖檔。請確認此套件屬於該工作區。")
            if declared and declared not in LOCKS.values():
                warn("Unknown packageManager in package.json. Check the CI configuration.",
                     "無法辨識 package.json 的 packageManager，請核對 CI 設定。")
                runner = None
            elif declared:
                runner = declared
                if managers - {runner}:
                    warn("Lockfiles disagree with packageManager. Confirm the manager in CI.",
                         "鎖檔與 packageManager 不一致，請確認 CI 使用的套件管理工具。")
            elif len(managers) > 1:
                runner = None
                warn("Multiple package managers detected. Check CI before choosing one.",
                     "偵測到多種套件管理工具，請先核對 CI 設定再選用。")
            else:
                runner = next(iter(managers), "npm")
                if not managers:
                    warn("No manager declared or locked. npm is a tentative default.",
                         "未指定套件管理工具，也找不到鎖檔，暫時採用 npm。")

            scripts = package.get("scripts", {})
            if not isinstance(scripts, dict):
                warn("Expected scripts to be an object in package.json.",
                     "package.json 的 scripts 必須是物件。")
            elif runner:
                for name in NODE_CHECKS:
                    script = scripts.get(name)
                    if not isinstance(script, str) or not script.strip():
                        continue
                    if name == "test" and "Error: no test specified" in script:
                        warn("The npm test script is a placeholder.",
                             "npm test 仍是預設範例，尚未設定實際測試。")
                        continue
                    add(f"{runner} run {name}", f"package.json scripts.{name}")

    project = read("pyproject.toml", tomllib.loads) if exists("pyproject.toml") else {}
    tools = (project or {}).get("tool", {})
    if not isinstance(tools, dict):
        warn("Expected [tool] to be a table in pyproject.toml.",
             "pyproject.toml 的 [tool] 必須是 TOML 表格。")
        tools = {}
    for tool, command, configs in (
        ("ruff", "python -m ruff check .", ("ruff.toml", ".ruff.toml")),
        ("mypy", "python -m mypy .", ("mypy.ini", ".mypy.ini")),
        ("pytest", "python -m pytest", ("pytest.ini", ".pytest.ini", "pytest.toml", ".pytest.toml")),
    ):
        config = next((p for p in configs if exists(p)), None)
        if config or isinstance(tools.get(tool), dict):
            add(command, config or f"pyproject.toml [tool.{tool}]")
    if not any(c["command"] == "python -m pytest" for c in checks):
        tests = root / "tests"
        if tests.is_dir() and plain_directory(tests):
            samples = [p for p in sorted(tests.glob("test*.py")) if exists(p.relative_to(root))]
            frameworks = set()
            for sample in samples[:20]:
                frameworks.update(test_frameworks(sample))
            if "pytest" in frameworks:
                add("python -m pytest", "tests/ 中有匯入 pytest" if zh else "pytest imports in tests/")
            elif "unittest" in frameworks:
                add("python -m unittest discover -s tests -v",
                    "tests/ 中有匯入 unittest" if zh else "unittest imports in tests/")
            elif samples:
                warn("Python tests found in tests/. Confirm the runner in CI or project docs.",
                     "在 tests/ 找到 Python 測試。請查閱 CI 設定或專案文件，確認使用哪種測試工具。")

    if exists("Cargo.toml"):
        manifest = read("Cargo.toml", tomllib.loads)
        if manifest and isinstance(manifest.get("package"), dict):
            name = manifest["package"].get("name")
            if isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]*", name):
                add(f"cargo check -p {name}", "Cargo.toml [package]")
                add(f"cargo test -p {name}", "Cargo.toml [package]")
            else:
                warn("Check the package name in Cargo.toml before choosing a crate.",
                     "選擇 crate 前，請先核對 Cargo.toml 的套件名稱。")
        elif manifest and "workspace" in manifest:
            warn("Virtual Cargo workspace. Select an affected member and check that directory.",
                 "這是 Cargo 虛擬工作區。請選擇受影響的成員套件，檢查該套件的目錄。")

    if exists("go.mod"):
        add("go test ./...", "go.mod")

    if not checks:
        warn("No commands inferred. Read the project documentation and CI.",
             "無法推斷檢查指令，請查閱專案文件及 CI 設定。")
    return {"checks": checks, "warnings": warnings}


def workspace(root, depth, *, zh=False):
    """Breadth-first search with a directory budget and explicit coverage warnings."""
    queue = deque([(root, 0, set())])
    projects, warnings = [], []
    seen = 1
    limited = False
    while queue:
        folder, level, locks = queue.popleft()
        relative = folder.relative_to(root).as_posix()
        try:
            children = sorted(folder.iterdir(), key=lambda path: path.name)
            files = {p.name for p in children if p.name in (*MARKERS, *LOCKS)
                     and not p.is_symlink() and p.is_file()}
            tests = folder / "tests"
            if files.intersection(MARKERS) or (tests.is_dir() and plain_directory(tests)
                                               and any(tests.glob("test*.py"))):
                projects.append({"directory": relative, **plan(folder, locks, zh=zh)})
            if level >= depth:
                continue
            locks = {LOCKS[name] for name in files if name in LOCKS} or locks
            for child in children:
                if child.name.startswith(".") or child.name in SKIP or not plain_directory(child):
                    continue
                if seen >= 500:
                    limited = True
                    break
                seen += 1
                queue.append((child, level + 1, locks))
        except OSError:
            warnings.append(f"無法完整讀取 {relative}。" if zh else f"Could not finish reading {relative}.")
    if limited:
        warnings.append("已達 500 個目錄的掃描上限，請分別檢查子專案。" if zh else
                        "Stopped discovery at 500 directories. Inspect subprojects separately.")
    if not projects:
        warnings.append("在指定深度內找不到可辨識的專案。" if zh else
                        "No supported project markers found at this depth.")
    return {"projects": projects, "depth": depth, "directories_seen": seen, "warnings": warnings}


def depth_zh_tw(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("請輸入 1 到 5 之間的整數。") from None
    if not 1 <= number <= 5:
        raise argparse.ArgumentTypeError("請輸入 1 到 5 之間的整數。")
    return number


def main():
    # Read the language before argparse handles --help.
    language = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    option = language.add_argument("--lang", choices=("en", "zh-TW"), default="en")
    zh = language.parse_known_args()[0].lang == "zh-TW"
    if zh:
        sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    option.help = "顯示語言（預設為英文）" if zh else "display language (default: en)"
    parser = argparse.ArgumentParser(parents=[language], add_help=not zh, description=(
        "為單一專案或多套件儲存庫規劃檢查指令，不執行專案程式碼。" if zh else __doc__))
    if zh:
        parser.add_argument("-h", "--help", action="help", help="顯示說明後結束")
    parser.add_argument("root", type=Path, nargs="?", default=Path.cwd(),
                        help="專案目錄" if zh else "one project directory")
    parser.add_argument("--json", action="store_true",
                        help="以 JSON 輸出檢查計畫" if zh else "print a machine-readable plan")
    depth = depth_zh_tw if zh and "--json" not in sys.argv[1:] else int
    parser.add_argument("--depth", type=depth, choices=range(1, 6),
                        help="向下搜尋 1 到 5 層，最多掃描 500 個目錄" if zh else
                             "discover projects up to 1–5 levels down, at most 500 directories")
    args = parser.parse_args()
    zh = zh and not args.json
    if not args.root.is_dir():
        parser.error("root 必須是目錄" if zh else "root must be a directory")
    result = workspace(args.root, args.depth, zh=zh) if args.depth else plan(args.root, zh=zh)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print("建議的檢查指令（尚未執行）" if zh else "Suggested checks (nothing executed)")
        for project in result.get("projects", [result]):
            if args.depth:
                print(json.dumps(project["directory"], ensure_ascii=False))
            for check in project["checks"]:
                print(f"  {check['command']}  [{check['source']}]")
            for warning in project["warnings"]:
                print(f"  ! {warning}")
        if args.depth:
            for warning in result["warnings"]:
                print(f"  ! {warning}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    main()
