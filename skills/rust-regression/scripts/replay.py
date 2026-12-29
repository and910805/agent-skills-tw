"""Compare the same Rust integration test in temporary copies of two trusted trees."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import tomllib


TARGET = "local_regression_probe"


class InvalidInput(ValueError):
    def __init__(self, message, zh_tw):
        super().__init__(message)
        self.zh_tw = zh_tw


def error_zh_tw(error):
    if isinstance(error, InvalidInput):
        return error.zh_tw
    if isinstance(error, FileExistsError):
        return f"檔案或目錄 {error.filename} 已存在，無法加入回歸測試。"
    if isinstance(error, FileNotFoundError):
        return f"找不到檔案或目錄 {error.filename}。請確認路徑及 Cargo 工具鏈。"
    if isinstance(error, PermissionError):
        return f"沒有權限存取 {error.filename}。"
    if isinstance(error, KeyError):
        return f"Cargo.toml 缺少 {error}，請確認 --member 指向套件目錄。"
    return f"無法重播 Rust 測試。{error}"


def ignore(folder, names):
    skip = {".git", ".hg", ".svn", "target", ".env"}
    for name in set(names) - skip:
        path = Path(folder, name)
        info = path.lstat()
        if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or not (
            stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)
        ):
            raise InvalidInput(f"unsupported link or special file: {path}",
                               f"不支援連結或特殊檔案 {path}。")
    return skip


def prepare(source, destination, member, probe):
    shutil.copytree(source, destination, ignore=ignore)
    crate = destination / member
    with (crate / "Cargo.toml").open("rb") as stream:
        manifest = tomllib.load(stream)
    package = manifest["package"]
    if not re.fullmatch(r"[\w-]+", package["name"]) or package["name"].startswith("-"):
        raise InvalidInput("invalid package name", "套件名稱格式有誤。")
    if not package.get("autotests", True):
        raise InvalidInput("this package disables integration test discovery",
                           "此套件已停用自動探索整合測試。")
    if any(t.get("name") == TARGET for t in manifest.get("test", [])):
        raise InvalidInput("probe target name already declared", f"套件已宣告同名的測試目標 {TARGET}。")
    tests = crate / "tests"
    tests.mkdir(exist_ok=True)
    if (tests / TARGET).exists():
        raise InvalidInput("probe directory already exists", f"測試目錄 tests/{TARGET} 已存在。")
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
        raise InvalidInput("temporary directory must be outside both source trees",
                           "暫存目錄必須位於兩份原始碼目錄之外。")
    if args.member.anchor or ".." in args.member.parts:
        raise InvalidInput("--member must be a relative directory inside the tree",
                           "--member 必須是工作區內的相對目錄。")
    if not re.fullmatch(r"\w+(?:::\w+)*", args.case) or not args.signature.strip():
        raise InvalidInput("provide a Rust test name and a nonempty failure signature",
                           "請提供完整的 Rust 測試名稱與非空白的失敗訊息片段。")
    probe = args.probe.read_bytes()
    evidence = {"before": [], "after": []}
    expected = None
    for _ in range(args.repeat):
        for side, source in sources.items():
            with tempfile.TemporaryDirectory(prefix="rust-replay-", dir=scratch) as temp:
                folder = Path(temp) / "tree"
                package = prepare(source, folder, args.member, probe)
                if expected is not None and expected != package:
                    raise InvalidInput("package names differ between samples", "兩份原始碼的套件名稱不一致。")
                expected = package
                evidence[side].append(attempt(folder, package, args.case, args.signature))
    conclusion, code = verdict(evidence["before"], evidence["after"])
    return dict(package=expected, case=args.case, verdict=conclusion, **evidence), code


def render(result, *, zh=False):
    outcomes = {
        "pass": ("passed", "通過"),
        "matching-failure": ("expected failure", "失敗訊息符合預期"),
        "different-failure": ("different failure", "失敗訊息與預期不同"),
        "no-single-test": ("could not confirm a single test ran", "無法確認只執行了一項測試"),
        "inconclusive": ("inconclusive", "證據不足"),
    }
    verdicts = {
        "regression-covered": ("Expected failure before the fix, pass afterward.",
                               "修正前出現預期的錯誤，修正後測試通過。"),
        "not-reproduced": ("Both versions passed.", "兩版皆通過，未重現問題。"),
        "still-failing": ("Both versions failed as reported.", "兩版皆出現相同的預期錯誤。"),
        "new-failure": ("Only the new version failed.", "只有新版出現預期的錯誤。"),
        "unstable": ("Results varied between rounds.", "同一版本在各輪的結果不一致。"),
        "inconclusive": ("Insufficient evidence to compare versions.", "證據不足，無法判斷修正結果。"),
    }
    package, case = result["package"], result["case"]
    lines = [f"套件 {package}  測試 {case}" if zh else f"Package {package}  Test {case}"]
    for side, label in (("before", "修正前"), ("after", "修正後")):
        for index, run in enumerate(result[side], 1):
            outcome = outcomes[run["outcome"]][zh]
            lines.append(f"{label} 第 {index} 輪  {outcome}（結束碼 {run['exit']}）" if zh else
                         f"{side.capitalize()} round {index}  {outcome} (exit {run['exit']})")
    code = result["verdict"]
    lines.append(f"{'結論' if zh else 'Verdict'}  {code}  {verdicts[code][zh]}")
    return "\n".join(lines)


def main():
    # Resolve the display language before argparse processes --help.
    language = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    option = language.add_argument("--lang", choices=("en", "zh-TW"), default="en")
    zh = language.parse_known_args()[0].lang == "zh-TW"
    option.help = "顯示語言（預設為英文）" if zh else "display language (default: en)"
    cli = argparse.ArgumentParser(parents=[language], add_help=not zh, description=(
        "在兩份可信任原始碼的暫存副本中重播同一個 Rust 整合測試，比較修正前後的結果。"
        if zh else __doc__))
    if zh:
        cli.add_argument("-h", "--help", action="help", help="顯示說明後結束")
    cli.add_argument("before", type=Path, help="修正前的原始碼目錄" if zh else "source tree before the fix")
    cli.add_argument("after", type=Path, help="修正後的原始碼目錄" if zh else "source tree after the fix")
    cli.add_argument("--probe", type=Path, required=True,
                     help="單檔整合測試的路徑" if zh else "single-file integration test")
    cli.add_argument("--case", required=True, help=(
        "完整的測試名稱，包含模組路徑" if zh else "exact libtest name, including any modules"))
    cli.add_argument("--signature", required=True, help=(
        "預期在失敗訊息中出現的文字片段" if zh else "expected substring in failure output"))
    cli.add_argument("--member", type=Path, default=Path("."), help=(
        "套件在工作區中的相對目錄" if zh else "relative crate directory"))
    cli.add_argument("--repeat", type=int, choices=range(1, 11), default=2, help=(
        "每個版本的測試輪數（預設為 2）" if zh else "rounds per version (default: 2)"))
    cli.add_argument("--text", action="store_true", help=(
        "以文字顯示各輪結果與結論（預設輸出 JSON）" if zh else
        "show each round and the verdict as text (default: JSON)"))
    args = cli.parse_args()
    try:
        result, code = replay(args)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError) as err:
        cli.error(error_zh_tw(err) if zh else str(err))
    print(render(result, zh=zh) if args.text else json.dumps(result, indent=2))
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    raise SystemExit(main())
