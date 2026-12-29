"""Build a read-only test plan from local Cargo manifests. Python 3.11+."""

import argparse
import json
from pathlib import Path
import re
import stat
import sys
import tomllib


class InvalidInput(ValueError):
    def __init__(self, message, zh_tw):
        super().__init__(message)
        self.zh_tw = zh_tw


def error_zh_tw(error):
    if isinstance(error, InvalidInput):
        return error.zh_tw
    if isinstance(error, FileNotFoundError):
        return f"找不到檔案或目錄 {error.filename}。"
    if isinstance(error, PermissionError):
        return f"沒有權限存取 {error.filename}。"
    if isinstance(error, KeyError):
        return f"Cargo.toml 缺少 {error}，請檢查套件與相依設定。"
    return f"無法讀取 Cargo 工作區。{error}"


def read_manifest(folder):
    manifest = folder / "Cargo.toml"
    if manifest.is_symlink():
        raise InvalidInput(f"linked manifest not supported: {manifest}",
                           f"不支援以符號連結指定的 Cargo.toml 檔案 {manifest}。")
    with manifest.open("rb") as stream:
        return tomllib.load(stream)


def expand(root, patterns, warnings, *, zh=False):
    result = set()
    for pattern in patterns:
        if Path(pattern).anchor or ".." in Path(pattern).parts:
            raise InvalidInput(f"workspace pattern outside root: {pattern!r}",
                               f"路徑模式 {pattern!r} 必須是工作區內的相對路徑。")
        if pattern and Path(pattern) == Path("."):
            result.add(root)
            continue
        matches = {p.resolve() for p in root.glob(pattern) if p.is_dir()}
        if not matches:
            warnings.add(f"工作區內沒有符合路徑模式 {pattern!r} 的目錄。" if zh else
                         f"no match for workspace pattern {pattern!r}")
        if any(not p.is_relative_to(root) for p in matches):
            raise InvalidInput(f"workspace pattern crosses root: {pattern!r}",
                               f"路徑模式 {pattern!r} 指向工作區外的目錄。")
        result.update(matches)
    return result


def path_dependencies(folder, manifest, root, inherited):
    # Target and dev edges matter when selecting checks. Include optional edges too.
    for section in (manifest, *manifest.get("target", {}).values()):
        for kind in ("dependencies", "dev-dependencies", "build-dependencies"):
            for alias, spec in section.get(kind, {}).items():
                base = folder
                if isinstance(spec, dict) and spec.get("workspace"):
                    base, spec = root, inherited[alias]
                if isinstance(spec, dict) and "path" in spec:
                    yield (base / spec["path"]).resolve()


def workspace(root, warnings, *, zh=False):
    main = read_manifest(root)
    config = main.get("workspace", {})
    pending = expand(root, config.get("members", []), warnings, zh=zh)
    excluded = expand(root, config.get("exclude", []), warnings, zh=zh)
    pending.difference_update(excluded)
    if "package" in main:
        pending.add(root)
    names, paths, manifests = {}, {}, {}
    while pending:
        folder = pending.pop()
        if not (folder / "Cargo.toml").resolve().is_relative_to(root):
            raise InvalidInput(f"manifest outside workspace: {folder}",
                               f"{folder} 的 Cargo.toml 位於工作區外。")
        data = main if folder == root else read_manifest(folder)
        name = data["package"]["name"]
        if not re.fullmatch(r"[\w-]+", name) or name.startswith("-") or name in manifests:
            raise InvalidInput(f"unsupported or duplicate package name: {name!r}",
                               f"套件名稱 {name!r} 重複或格式不受支援。")
        names[folder], manifests[name] = name, data
        deps = set(path_dependencies(folder, data, root, config.get("dependencies", {})))
        paths[name] = deps
        for dep in deps:
            if dep in names:
                continue
            if "workspace" in main and dep.is_relative_to(root) and dep not in excluded:
                pending.add(dep)
            else:
                warnings.add(f"相依套件 {dep} 不在所選的工作區內。" if zh else
                             f"dependency outside selected workspace: {dep}")
    if not names:
        raise InvalidInput("no package found under the supplied workspace root",
                           "指定的工作區根目錄下找不到套件。")
    graph = {n: {names[p] for p in deps if p in names} for n, deps in paths.items()}
    return names, manifests, graph


def integration_tests(folder, data):
    tests = {entry["name"] for entry in data.get("test", [])}
    if data["package"].get("autotests", True):
        tests.update(p.stem for p in (folder / "tests").glob("*.rs") if p.is_file())
        tests.update(p.parent.name for p in (folder / "tests").glob("*/main.rs") if p.is_file())
    return sorted(tests)


def footprint(root):
    # Count logical file lengths only. Never descend into links or Windows junctions.
    totals, unreadable = {}, 0
    target = root / "target"
    queue = [target]
    while queue:
        item = queue.pop()
        try:
            info = item.lstat()
            if stat.S_ISLNK(info.st_mode) or (
                getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            ):
                continue
            if stat.S_ISDIR(info.st_mode):
                queue.extend(item.iterdir())
            elif stat.S_ISREG(info.st_mode):
                parts = item.relative_to(target).parts
                group = "/".join(parts[:2]) if len(parts) >= 3 else (
                    parts[0] if len(parts) == 2 else "."
                )
                totals[group] = totals.get(group, 0) + info.st_size
        except FileNotFoundError:
            if item != target:
                unreadable += 1
        except OSError:
            unreadable += 1
    return {"bytes": sum(totals.values()), "by_directory": totals, "unreadable": unreadable}


def plan(root, packages, changed, measure, *, zh=False):
    warnings = set()
    names, manifests, graph = workspace(root, warnings, zh=zh)
    selected = set(packages)
    unknown = selected.difference(graph)
    if unknown:
        missing = ", ".join(sorted(unknown))
        raise InvalidInput(f"unknown package: {missing}", f"找不到套件 {missing}。")
    for entry in changed:
        path = (root / entry).resolve()
        if not path.is_relative_to(root):
            raise InvalidInput(f"changed path outside workspace: {entry}",
                               f"變更路徑 {entry} 位於工作區外。")
        relative = path.relative_to(root)
        owners = [p for p in names if path.is_relative_to(p)]
        if (not owners or relative.as_posix() in {
            "Cargo.toml", "Cargo.lock", "rust-toolchain", "rust-toolchain.toml"
        } or ".cargo" in relative.parts):
            warnings.add(f"{entry} 是共用檔案或無法歸屬單一套件，已選取全部套件。" if zh else
                         f"shared or unassigned change, selecting all packages: {entry}")
            selected.update(graph)
        else:
            selected.add(names[max(owners, key=lambda p: len(p.parts))])
    if not selected:
        selected.update(graph)

    # Breadth-first traversal handles cycles introduced by dev-dependencies.
    groups = [sorted(selected)]
    covered = set(selected)
    while True:
        more = {n for n, deps in graph.items() if deps.intersection(groups[-1])} - covered
        if not more:
            break
        groups.append(sorted(more))
        covered.update(more)
    if not (root / "Cargo.lock").is_file():
        warnings.add("缺少 Cargo.lock，使用 --locked 可能會失敗。請在暫存副本中確認。" if zh else
                     "Cargo.lock absent: --locked may fail. Check in a disposable copy.")
    folders = {name: folder for folder, name in names.items()}
    checks = []
    for depth, group in enumerate(groups):
        for name in group:
            checks.append({
                "package": name,
                "path": folders[name].relative_to(root).as_posix(),
                "distance": depth,
                "path_dependencies": sorted(graph[name]),
                "integration_tests": integration_tests(folders[name], manifests[name]),
                "suggestion": f"cargo test --locked --offline -p {name}",
            })
    result = {"checks": checks, "warnings": sorted(warnings)}
    if measure:
        result["target"] = footprint(root)
    return result


def main():
    # Resolve the display language before argparse processes --help.
    language = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    option = language.add_argument("--lang", choices=("en", "zh-TW"), default="en")
    zh = language.parse_known_args()[0].lang == "zh-TW"
    option.help = "顯示語言（預設為英文）" if zh else "display language (default: en)"
    cli = argparse.ArgumentParser(parents=[language], add_help=not zh, description=(
        "讀取本機 Cargo.toml，規劃工作區的測試順序。需要 Python 3.11 以上，無須執行 Rust 程式。"
        if zh else __doc__))
    if zh:
        cli.add_argument("-h", "--help", action="help", help="顯示說明後結束")
    cli.add_argument("root", type=Path, nargs="?", default=Path.cwd(),
                     help="工作區或單一套件的根目錄（預設為目前目錄）" if zh else
                          "workspace or package root (default: current directory)")
    select = cli.add_mutually_exclusive_group()
    select.add_argument("-p", "--package", action="append", default=[],
                        help="指定套件名稱，可重複使用" if zh else "package name (repeatable)")
    select.add_argument("--changed", action="append", default=[],
                        help="相對於根目錄的變更路徑，可重複使用" if zh else
                             "changed path relative to root (repeatable)")
    cli.add_argument("--footprint", action="store_true", help=(
        "統計本機 target/ 內的檔案大小（位元組）" if zh else "measure local target/ in bytes"))
    cli.add_argument("--json", action="store_true", help=(
        "以 JSON 輸出計畫，保留英文欄位及警告" if zh else "print the plan as JSON"))
    args = cli.parse_args()
    zh = zh and not args.json
    try:
        data = plan(args.root.resolve(), args.package, args.changed, args.footprint, zh=zh)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError) as err:
        cli.error(error_zh_tw(err) if zh else str(err))
    if args.json:
        print(json.dumps(data, indent=2, sort_keys=True))
        return
    for item in data["checks"]:
        distance = f"相依距離 {item['distance']}" if zh else item["distance"]
        print(f"[{distance}] {item['path']}  {item['suggestion']}")
        if item["integration_tests"]:
            label = "    --test 候選目標" if zh else "    --test candidates:"
            print(label, ", ".join(item["integration_tests"]))
    if "target" in data:
        size = data["target"]
        print(f"target/ 共 {size['bytes']} 位元組，無法讀取 {size['unreadable']} 項" if zh else
              f"target/: {size['bytes']} bytes, unreadable: {size['unreadable']}")
        for path, count in sorted(size["by_directory"].items(), key=lambda p: (-p[1], p[0])):
            print(f"  {count:>12}  {path}")
    for note in data["warnings"]:
        print("警告" if zh else "warning:", note, file=sys.stderr)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    main()
