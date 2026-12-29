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


def plan(root, inherited=()):
    checks, warnings = [], []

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
            warnings.append(f"Cannot read or parse {name}. Check the file before running commands.")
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
                warnings.append("Using an ancestor lockfile. Confirm workspace membership.")
            if declared and declared not in LOCKS.values():
                warnings.append("Unknown packageManager in package.json. Check the CI configuration.")
                runner = None
            elif declared:
                runner = declared
                if managers - {runner}:
                    warnings.append("Lockfiles disagree with packageManager. Confirm the manager in CI.")
            elif len(managers) > 1:
                runner = None
                warnings.append("Multiple package managers detected. Check CI before choosing one.")
            else:
                runner = next(iter(managers), "npm")
                if not managers:
                    warnings.append("No manager declared or locked. npm is a tentative default.")

            scripts = package.get("scripts", {})
            if not isinstance(scripts, dict):
                warnings.append("Expected scripts to be an object in package.json.")
            elif runner:
                for name in NODE_CHECKS:
                    script = scripts.get(name)
                    if not isinstance(script, str) or not script.strip():
                        continue
                    if name == "test" and "Error: no test specified" in script:
                        warnings.append("The npm test script is a placeholder.")
                        continue
                    add(f"{runner} run {name}", f"package.json scripts.{name}")

    project = read("pyproject.toml", tomllib.loads) if exists("pyproject.toml") else {}
    tools = (project or {}).get("tool", {})
    if not isinstance(tools, dict):
        warnings.append("Expected [tool] to be a table in pyproject.toml.")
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
                add("python -m pytest", "pytest imports in tests/")
            elif "unittest" in frameworks:
                add("python -m unittest discover -s tests -v", "unittest imports in tests/")
            elif samples:
                warnings.append("Python tests found in tests/. Confirm the runner in CI or project docs.")

    if exists("Cargo.toml"):
        manifest = read("Cargo.toml", tomllib.loads)
        if manifest and isinstance(manifest.get("package"), dict):
            name = manifest["package"].get("name")
            if isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]*", name):
                add(f"cargo check -p {name}", "Cargo.toml [package]")
                add(f"cargo test -p {name}", "Cargo.toml [package]")
            else:
                warnings.append("Check the package name in Cargo.toml before choosing a crate.")
        elif manifest and "workspace" in manifest:
            warnings.append("Virtual Cargo workspace. Select an affected member and check that directory.")

    if exists("go.mod"):
        add("go test ./...", "go.mod")

    if not checks:
        warnings.append("No commands inferred. Read the project documentation and CI.")
    return {"checks": checks, "warnings": warnings}


def workspace(root, depth):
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
                projects.append({"directory": relative, **plan(folder, locks)})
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
            warnings.append(f"Could not finish reading {relative}.")
    if limited:
        warnings.append("Stopped discovery at 500 directories. Inspect subprojects separately.")
    if not projects:
        warnings.append("No supported project markers found at this depth.")
    return {"projects": projects, "depth": depth, "directories_seen": seen, "warnings": warnings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=Path.cwd(), help="one project directory")
    parser.add_argument("--json", action="store_true", help="print a machine-readable plan")
    parser.add_argument("--depth", type=int, choices=range(1, 6),
                        help="discover projects up to 1–5 levels down, at most 500 directories")
    args = parser.parse_args()
    if not args.root.is_dir():
        parser.error("root must be a directory")
    result = workspace(args.root, args.depth) if args.depth else plan(args.root)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
        print("Suggested checks (nothing executed)")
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
    main()
