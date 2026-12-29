"""Check command-line behavior without printing the child command or its output."""

import argparse
import json
import os
from pathlib import Path
import queue
import signal
import subprocess
import sys
import threading
import time


MIB = 1024 * 1024
DEFAULTS = dict(exit_code=0, timeout=5, max_bytes=MIB, format="any", keys=[],
                stderr="any", error_key=None)
FORMATS = ("any", "empty", "json", "ndjson")
STDERR = ("any", "empty", "nonempty")


class Invalid(ValueError):
    """A safe-to-print configuration diagnostic."""

    def __init__(self, en, tw):
        super().__init__(en)
        self.tw = tw


class Options(argparse.ArgumentParser):
    def error(self, message):
        # argparse's error messages can quote a command, a path, or a secret.
        raise Invalid("invalid options, see --help", "選項有誤，請參閱 --help")


def reject_constant(value):
    raise ValueError


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def parse_json(text):
    return json.loads(text, object_pairs_hook=unique_object, parse_constant=reject_constant)


def check_case(raw, number):
    def require(condition, reason, tw):
        if not condition:
            raise Invalid(f"case {number} - {reason}", f"案例 {number} - {tw}")

    require(isinstance(raw, dict), "expected an object", "案例必須是物件")
    require(not (raw.keys() - DEFAULTS.keys() - {"argv"}), "unknown case field", "案例含有未知的欄位")
    case = DEFAULTS | raw
    args = case.get("argv")
    require(isinstance(args, list) and args and
            all(isinstance(s, str) and "\x00" not in s for s in args) and args[0],
            "argv needs a program and string arguments without NUL",
            "argv 必須指定程式，所有引數都必須是不含 NUL 的字串")
    if args[0] == "{python}":
        case["argv"] = [sys.executable, *args[1:]]
    require(type(case["exit_code"]) is int, "exit_code must be an integer", "exit_code 必須是整數")
    seconds = case["timeout"]
    require(type(seconds) in (int, float) and 0 < seconds <= 300, "timeout must be in (0, 300]",
            "timeout 必須大於 0 且不超過 300 秒")
    limit = case["max_bytes"]
    require(type(limit) is int and 1 <= limit <= 8 * MIB, "max_bytes must be in [1, 8388608]",
            "max_bytes 必須是 1 到 8388608 之間的整數")
    require(case["format"] in FORMATS and case["stderr"] in STDERR, "invalid format or stderr mode",
            "format 或 stderr 設定有誤")
    keys = case["keys"]
    require(isinstance(keys, list) and all(isinstance(k, str) and k for k in keys),
            "keys must be an array of nonempty strings", "keys 必須是由非空字串組成的陣列")
    require(not keys or case["format"] in ("json", "ndjson"), "keys need format json or ndjson",
            "指定 keys 時，format 必須是 json 或 ndjson")
    key = case["error_key"]
    require(key is None or (isinstance(key, str) and key and case["stderr"] != "empty"),
            "error_key needs a nonempty string and cannot be paired with empty stderr",
            "error_key 必須是非空字串，且 stderr 不可設為 empty")
    return case


def read_suite(path):
    try:
        with Path(path).open("rb") as file:
            data = file.read(MIB + 1)
    except (OSError, ValueError):
        raise Invalid("cannot read suite", "無法讀取測試檔")
    if len(data) > MIB:
        raise Invalid("suite exceeds 1 MiB", "測試檔超過 1 MiB")
    try:
        suite = parse_json(data.decode("utf-8"))
    except (ValueError, RecursionError):
        raise Invalid("suite must be valid UTF-8 JSON with unique keys",
                      "測試檔必須是有效的 UTF-8 JSON，且欄位名稱不可重複")
    if not isinstance(suite, dict) or set(suite) != {"cases"}:
        raise Invalid("suite must contain only the cases field", "測試檔的頂層必須只有 cases 欄位")
    cases = suite["cases"]
    if not isinstance(cases, list) or not 1 <= len(cases) <= 100:
        raise Invalid("cases must be an array of 1 to 100 entries", "cases 必須是包含 1 到 100 個案例的陣列")
    # Validate the entire suite before starting even the first child.
    return [check_case(case, i) for i, case in enumerate(cases, 1)]


def options(flags, argv, language, zh):
    parser = Options(
        parents=[language], add_help=not zh,
        usage="%(prog)s [--lang {en,zh-TW}] [--json] [checks] -- PROGRAM [ARG ...]\n"
              "       %(prog)s [--lang {en,zh-TW}] [--json] --suite FILE",
        description="執行可信的指令，關閉 stdin 輸入，透過管線接收 stdout 和 stderr。" if zh else
                    "Run trusted commands with stdin closed to input and both outputs piped.",
        epilog="退出碼 0 代表通過，1 代表檢查或啟動失敗，2 代表輸入有誤。" if zh else
               "Exit 0 for success, 1 for failed checks or launch, 2 for invalid input.",
        allow_abbrev=False, argument_default=argparse.SUPPRESS,
    )
    if zh:
        parser.add_argument("-h", "--help", action="help", help="顯示說明後結束")
    parser.add_argument("--json", action="store_true",
                        help="以 JSON 輸出報告" if zh else "write a JSON report")
    parser.add_argument("--suite", metavar="FILE",
                        help="讀取含 cases 欄位的 JSON 測試檔" if zh else "load a JSON object containing cases")
    parser.add_argument("--exit-code", type=int,
                        help="預期的退出碼（預設 0）" if zh else "expected status (default 0)")
    parser.add_argument("--timeout", type=float,
                        help="每個案例的秒數上限（預設 5，最多 300）" if zh else
                             "seconds per case (default 5, max 300)")
    parser.add_argument("--max-bytes", type=int,
                        help="每個輸出串流的位元組上限（預設 1048576，最多 8388608）" if zh else
                             "per stream (default 1048576, max 8388608)")
    parser.add_argument("--format", choices=FORMATS,
                        help="檢查 stdout 的格式（預設 any）" if zh else "stdout check (default any)")
    parser.add_argument("--key", action="append", dest="keys", metavar="KEY",
                        help="stdout 必須包含的頂層欄位，可重複指定" if zh else
                             "required top-level stdout field, repeatable")
    parser.add_argument("--stderr", choices=STDERR,
                        help="檢查 stderr 是否有輸出（預設 any）" if zh else "stderr check (default any)")
    parser.add_argument("--error-key",
                        help="要求 stderr 是含指定頂層欄位的 JSON 物件" if zh else
                             "require this top-level field in a stderr JSON object")
    args = vars(parser.parse_args(flags))
    args.pop("json", None)
    args.pop("lang")
    if "suite" in args:
        if argv is not None or len(args) != 1:
            raise Invalid("use --suite only with optional --json", "--suite 只能搭配 --lang 和 --json")
        return read_suite(args["suite"])
    if not argv:
        raise Invalid("provide a command after -- or use --suite FILE", "請在 -- 後指定指令，或使用 --suite FILE")
    return [check_case(dict(args, argv=argv), 1)]


def drain(pipe, name, limit, results, zh):
    # Stop at the first excess byte, including on an endless line without LF.
    data = bytearray()
    try:
        with pipe:
            while chunk := pipe.read(min(65536, limit + 1 - len(data))):
                data.extend(chunk)
                if len(data) > limit:
                    results.put((name, None, f"{name} 超過 {limit} 位元組" if zh else
                                 f"{name} exceeded {limit} bytes"))
                    return
    except OSError:
        results.put((name, None, f"無法讀取 {name}" if zh else f"cannot read {name}"))
        return
    results.put((name, data, None))


def capture(case, *, zh=False):
    # A separate reader for each stream also works with Windows anonymous pipes.
    deadline = time.monotonic() + case["timeout"]
    platform = (dict(creationflags=subprocess.CREATE_NO_WINDOW) if os.name == "nt"
                else dict(start_new_session=True))
    try:
        child = subprocess.Popen(case["argv"], stdin=subprocess.PIPE, bufsize=0,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, **platform)
    except FileNotFoundError:
        return None, {}, "找不到程式" if zh else "program not found"
    except PermissionError:
        return None, {}, "沒有權限啟動程式" if zh else "permission denied launching program"
    except (OSError, ValueError, subprocess.SubprocessError):
        return None, {}, "無法啟動程式" if zh else "cannot launch program"

    results = queue.Queue()
    streams = {}
    try:
        # Windows NUL can report isatty() == True. A closed pipe always gives EOF.
        child.stdin.close()
        for name in ("stdout", "stderr"):
            threading.Thread(target=drain, daemon=True,
                             args=(getattr(child, name), name, case["max_bytes"], results, zh)).start()
        while len(streams) < 2:
            name, data, issue = results.get(timeout=max(0, deadline - time.monotonic()))
            if issue:
                return None, {}, issue
            streams[name] = data
        status = child.wait(timeout=max(0, deadline - time.monotonic()))
        return status, streams, None
    except (queue.Empty, subprocess.TimeoutExpired):
        return None, {}, (f"執行逾時（上限 {case['timeout']} 秒）" if zh else
                          f"timeout after {case['timeout']} seconds")
    finally:
        if child.returncode is None:
            try:
                if os.name == "posix":
                    os.killpg(child.pid, signal.SIGKILL)
                else:
                    child.kill()
            except ProcessLookupError:
                pass
            child.wait()


def validate_json(data, keys, *, stderr=False, ndjson=False, zh=False):
    source = "stderr" if stderr else "stdout"
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return f"{source} 並非 UTF-8 編碼" if zh else f"{source} is not UTF-8"
    lines = text.removesuffix("\n").split("\n") if ndjson else [text]
    for i, line in enumerate(lines, 1):
        where = source
        if ndjson:
            where = f"{source} 第 {i} 行" if zh else f"{source} line {i}"
        try:
            value = parse_json(line)
        except (ValueError, RecursionError):
            return (f"{where} 必須是有效的 JSON，且欄位名稱不可重複" if zh else
                    f"{where} needs valid JSON with unique keys")
        if (ndjson or keys) and not isinstance(value, dict):
            return f"{where} 必須是 JSON 物件" if zh else f"{where} needs a JSON object"
        for field, key in enumerate(keys, 1):
            if key not in value:
                return f"{where} 缺少必要欄位 #{field}" if zh else f"{where} missing required key #{field}"
    return None


def run(case, number, *, zh=False):
    status, streams, issue = capture(case, zh=zh)
    issues = []
    if issue:
        issues.append(issue)
    else:
        if status != case["exit_code"]:
            issues.append(f"預期退出碼為 {case['exit_code']}，實際為 {status}" if zh else
                          f"expected exit {case['exit_code']}, got {status}")
        out, err = streams["stdout"], streams["stderr"]
        fmt = case["format"]
        if fmt == "empty" and out:
            issues.append("stdout 不應有輸出" if zh else "expected empty stdout")
        if fmt in ("json", "ndjson"):
            issue = validate_json(out, case["keys"], ndjson=fmt == "ndjson", zh=zh)
            if issue:
                issues.append(issue)
        if case["stderr"] == "empty" and err:
            issues.append("stderr 不應有輸出" if zh else "expected empty stderr")
        if case["stderr"] == "nonempty" and not err:
            issues.append("stderr 應有輸出" if zh else "expected nonempty stderr")
        if case["error_key"] is not None:
            issue = validate_json(err, [case["error_key"]], stderr=True, zh=zh)
            if issue:
                issues.append(issue)
    return dict(case=number, ok=not issues, exit_code=status, issues=issues)


def main(args):
    split = args.index("--") if "--" in args else len(args)
    flags = args[:split]
    command = args[split + 1:] if split < len(args) else None
    machine = "--json" in flags
    zh = False
    try:
        # Parse only our flags, never a child's --lang, --json or --help.
        language = Options(add_help=False, allow_abbrev=False)
        option = language.add_argument("--lang", choices=("en", "zh-TW"), default="en")
        zh = language.parse_known_args(flags)[0].lang == "zh-TW"
        if zh:
            sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
            sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
        option.help = "顯示語言（預設為英文）" if zh else "display language (default: en)"
        cases = options(flags, command, language, zh)
    except Invalid as exc:
        if machine:
            print(json.dumps(dict(ok=False, cases=[], error=str(exc))))
        elif zh:
            print(f"錯誤 - {exc.tw}", file=sys.stderr)
        else:
            print(f"ERROR - {exc}", file=sys.stderr)
        return 2
    rows = [run(case, i, zh=zh and not machine) for i, case in enumerate(cases, 1)]
    ok = all(row["ok"] for row in rows)
    if machine:
        print(json.dumps(dict(ok=ok, cases=rows)))
    else:
        for row in rows:
            if zh:
                status = "通過" if row["ok"] else "失敗"
                detail = "、".join(row["issues"]) or f"退出碼 {row['exit_code']}"
            else:
                status = "PASS" if row["ok"] else "FAIL"
                detail = ", ".join(row["issues"]) or f"exit {row['exit_code']}"
            print(f"{status} #{row['case']} - {detail}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
