"""Build a read-only test plan from local Cargo manifests. Python 3.11+."""

import argparse
import json
from pathlib import Path
import re
import stat
import sys
import tomllib


def read_manifest(folder):
    manifest = folder / "Cargo.toml"
    if manifest.is_symlink():
        raise ValueError(f"linked manifest not supported: {manifest}")
    with manifest.open("rb") as stream:
        return tomllib.load(stream)


def expand(root, patterns, warnings):
    result = set()
    for pattern in patterns:
        if Path(pattern).anchor or ".." in Path(pattern).parts:
            raise ValueError(f"workspace pattern outside root: {pattern!r}")
        if pattern and Path(pattern) == Path("."):
            result.add(root)
            continue
        matches = {p.resolve() for p in root.glob(pattern) if p.is_dir()}
        if not matches:
            warnings.add(f"no match for workspace pattern {pattern!r}")
        if any(not p.is_relative_to(root) for p in matches):
            raise ValueError(f"workspace pattern crosses root: {pattern!r}")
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


def workspace(root, warnings):
    main = read_manifest(root)
    config = main.get("workspace", {})
    pending = expand(root, config.get("members", []), warnings)
    excluded = expand(root, config.get("exclude", []), warnings)
    pending.difference_update(excluded)
    if "package" in main:
        pending.add(root)
    names, paths, manifests = {}, {}, {}
    while pending:
        folder = pending.pop()
        if not (folder / "Cargo.toml").resolve().is_relative_to(root):
            raise ValueError(f"manifest outside workspace: {folder}")
        data = main if folder == root else read_manifest(folder)
        name = data["package"]["name"]
        if not re.fullmatch(r"[\w-]+", name) or name.startswith("-") or name in manifests:
            raise ValueError(f"unsupported or duplicate package name: {name!r}")
        names[folder], manifests[name] = name, data
        deps = set(path_dependencies(folder, data, root, config.get("dependencies", {})))
        paths[name] = deps
        for dep in deps:
            if dep in names:
                continue
            if "workspace" in main and dep.is_relative_to(root) and dep not in excluded:
                pending.add(dep)
            else:
                warnings.add(f"dependency outside selected workspace: {dep}")
    if not names:
        raise ValueError("no package found under the supplied workspace root")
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


def plan(root, packages, changed, measure):
    warnings = set()
    names, manifests, graph = workspace(root, warnings)
    selected = set(packages)
    unknown = selected.difference(graph)
    if unknown:
        raise ValueError("unknown package: " + ", ".join(sorted(unknown)))
    for entry in changed:
        path = (root / entry).resolve()
        if not path.is_relative_to(root):
            raise ValueError(f"changed path outside workspace: {entry}")
        relative = path.relative_to(root)
        owners = [p for p in names if path.is_relative_to(p)]
        if (not owners or relative.as_posix() in {
            "Cargo.toml", "Cargo.lock", "rust-toolchain", "rust-toolchain.toml"
        } or ".cargo" in relative.parts):
            warnings.add(f"shared or unassigned change, selecting all packages: {entry}")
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
        warnings.add("Cargo.lock absent: --locked may fail. Check in a disposable copy.")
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
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path, nargs="?", default=Path.cwd())
    select = cli.add_mutually_exclusive_group()
    select.add_argument("-p", "--package", action="append", default=[])
    select.add_argument("--changed", action="append", default=[], help="path relative to root")
    cli.add_argument("--footprint", action="store_true", help="measure local target/ in bytes")
    cli.add_argument("--json", action="store_true")
    args = cli.parse_args()
    try:
        data = plan(args.root.resolve(), args.package, args.changed, args.footprint)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError) as err:
        cli.error(str(err))
    if args.json:
        print(json.dumps(data, indent=2, sort_keys=True))
        return
    for item in data["checks"]:
        print(f"[{item['distance']}] {item['path']}  {item['suggestion']}")
        if item["integration_tests"]:
            print("    --test candidates:", ", ".join(item["integration_tests"]))
    if "target" in data:
        size = data["target"]
        print(f"target/: {size['bytes']} bytes, unreadable: {size['unreadable']}")
        for path, count in sorted(size["by_directory"].items(), key=lambda p: (-p[1], p[0])):
            print(f"  {count:>12}  {path}")
    for note in data["warnings"]:
        print("warning:", note, file=sys.stderr)


if __name__ == "__main__":
    main()
