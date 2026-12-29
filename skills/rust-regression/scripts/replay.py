"""Compare the same Rust integration test in temporary copies of two trusted trees."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import tomllib


TARGET = "local_regression_probe"


def ignore(folder, names):
    skip = {".git", ".hg", ".svn", "target", ".env"}
    for name in set(names) - skip:
        path = Path(folder, name)
        info = path.lstat()
        if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or not (
            stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)
        ):
            raise ValueError(f"unsupported link or special file: {path}")
    return skip


def prepare(source, destination, member, probe):
    shutil.copytree(source, destination, ignore=ignore)
    crate = destination / member
    with (crate / "Cargo.toml").open("rb") as stream:
        manifest = tomllib.load(stream)
    package = manifest["package"]
    if not re.fullmatch(r"[\w-]+", package["name"]) or package["name"].startswith("-"):
        raise ValueError("invalid package name")
    if not package.get("autotests", True):
        raise ValueError("this package disables integration test discovery")
    if any(t.get("name") == TARGET for t in manifest.get("test", [])):
        raise ValueError("probe target name already declared")
    tests = crate / "tests"
    tests.mkdir(exist_ok=True)
    if (tests / TARGET).exists():
        raise ValueError("probe directory already exists")
    with (tests / (TARGET + ".rs")).open("xb") as stream:
        stream.write(probe)
    return package["name"]


def classify(status, output, case, signature):
    # Ignore compilation diagnostics before the test harness started.
    lines = [line.strip() for line in output.splitlines()]
    if lines.count("running 1 test") != 1:
        return "no-single-test"
    lines = lines[lines.index("running 1 test") + 1:]
    passed = "test result: ok. 1 passed; 0 failed; 0 ignored;"
    failed = "test result: FAILED. 0 passed; 1 failed; 0 ignored;"
    if (status == 0 and f"test {case} ... ok" in lines
            and any(line.startswith(passed) for line in lines)):
        return "pass"
    header = f"---- {case} stdout ----"
    if (status == 101 and f"test {case} ... FAILED" in lines and header in lines
            and any(line.startswith(failed) for line in lines)):
        body = lines[lines.index(header) + 1:]
        if "failures:" in body:
            body = body[:body.index("failures:")]
        if any(signature in line for line in body):
            return "matching-failure"
        return "different-failure"
    return "inconclusive"


def attempt(folder, package, case, signature):
    env = dict(os.environ, CARGO_TARGET_DIR=str(folder.parent / "build"),
               CARGO_TERM_COLOR="never", CARGO_NET_OFFLINE="true")
    run = subprocess.run(
        ["cargo", "test", "--offline", "--locked", "-p", package, "--test", TARGET,
         "--", case, "--exact", "--test-threads=1", "--color", "never"],
        cwd=folder, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        encoding="utf-8", errors="replace", check=False,
    )
    outcome = classify(run.returncode, run.stdout, case, signature)
    return {"exit": run.returncode, "outcome": outcome}


def verdict(before, after):
    left = {run["outcome"] for run in before}
    right = {run["outcome"] for run in after}
    if (left | right) - {"pass", "matching-failure"}:
        return "inconclusive", 2
    if len(left) != 1 or len(right) != 1:
        return "unstable", 1
    if left == {"pass"}:
        return ("not-reproduced" if right == left else "new-failure"), 1
    if right == left:
        return "still-failing", 1
    return "regression-covered", 0


def replay(args):
    sources = {"before": args.before.resolve(strict=True), "after": args.after.resolve(strict=True)}
    scratch = Path(tempfile.gettempdir()).resolve()
    if any(scratch.is_relative_to(source) for source in sources.values()):
        raise ValueError("temporary directory must be outside both source trees")
    if args.member.anchor or ".." in args.member.parts:
        raise ValueError("--member must be a relative directory inside the tree")
    if not re.fullmatch(r"\w+(?:::\w+)*", args.case) or not args.signature.strip():
        raise ValueError("provide a Rust test name and a nonempty failure signature")
    probe = args.probe.read_bytes()
    evidence = {"before": [], "after": []}
    expected = None
    for _ in range(args.repeat):
        for side, source in sources.items():
            with tempfile.TemporaryDirectory(prefix="rust-replay-", dir=scratch) as temp:
                folder = Path(temp) / "tree"
                package = prepare(source, folder, args.member, probe)
                if expected is not None and expected != package:
                    raise ValueError("package names differ between samples")
                expected = package
                evidence[side].append(attempt(folder, package, args.case, args.signature))
    conclusion, code = verdict(evidence["before"], evidence["after"])
    return dict(package=expected, case=args.case, verdict=conclusion, **evidence), code


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("before", type=Path)
    cli.add_argument("after", type=Path)
    cli.add_argument("--probe", type=Path, required=True, help="single-file integration test")
    cli.add_argument("--case", required=True, help="exact libtest name, including any modules")
    cli.add_argument("--signature", required=True, help="expected substring in failure output")
    cli.add_argument("--member", type=Path, default=Path("."), help="relative crate directory")
    cli.add_argument("--repeat", type=int, choices=range(1, 11), default=2)
    args = cli.parse_args()
    try:
        result, code = replay(args)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError) as err:
        cli.error(str(err))
    print(json.dumps(result, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
