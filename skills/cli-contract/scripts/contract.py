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


class Options(argparse.ArgumentParser):
    def error(self, message):
        # argparse's error messages can quote a command, a path, or a secret.
        raise Invalid("invalid options, see --help")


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
    def require(condition, reason):
        if not condition:
            raise Invalid(f"case {number} - {reason}")

    require(isinstance(raw, dict), "expected an object")
    require(not (raw.keys() - DEFAULTS.keys() - {"argv"}), "unknown case field")
    case = DEFAULTS | raw
    args = case.get("argv")
    require(isinstance(args, list) and args and
            all(isinstance(s, str) and "\x00" not in s for s in args) and args[0],
            "argv needs a program and string arguments without NUL")
    if args[0] == "{python}":
        case["argv"] = [sys.executable, *args[1:]]
    require(type(case["exit_code"]) is int, "exit_code must be an integer")
    seconds = case["timeout"]
    require(type(seconds) in (int, float) and 0 < seconds <= 300, "timeout must be in (0, 300]")
    limit = case["max_bytes"]
    require(type(limit) is int and 1 <= limit <= 8 * MIB, "max_bytes must be in [1, 8388608]")
    require(case["format"] in FORMATS and case["stderr"] in STDERR, "invalid format or stderr mode")
    keys = case["keys"]
    require(isinstance(keys, list) and all(isinstance(k, str) and k for k in keys),
            "keys must be an array of nonempty strings")
    require(not keys or case["format"] in ("json", "ndjson"), "keys need format json or ndjson")
    key = case["error_key"]
    require(key is None or (isinstance(key, str) and key and case["stderr"] != "empty"),
            "error_key needs a nonempty string and cannot be paired with empty stderr")
    return case


def read_suite(path):
    try:
        with Path(path).open("rb") as file:
            data = file.read(MIB + 1)
    except (OSError, ValueError):
        raise Invalid("cannot read suite")
    if len(data) > MIB:
        raise Invalid("suite exceeds 1 MiB")
    try:
        suite = parse_json(data.decode("utf-8"))
    except (ValueError, RecursionError):
        raise Invalid("suite must be valid UTF-8 JSON with unique keys")
    if not isinstance(suite, dict) or set(suite) != {"cases"}:
        raise Invalid("suite must contain only the cases field")
    cases = suite["cases"]
    if not isinstance(cases, list) or not 1 <= len(cases) <= 100:
        raise Invalid("cases must be an array of 1 to 100 entries")
    # Validate the entire suite before starting even the first child.
    return [check_case(case, i) for i, case in enumerate(cases, 1)]


def options(flags, argv):
    parser = Options(
        usage="%(prog)s [--json] [checks] -- PROGRAM [ARG ...]\n"
              "       %(prog)s [--json] --suite FILE",
        description="Run trusted commands with stdin closed to input and both outputs piped.",
        epilog="Exit 0 for success, 1 for failed checks or launch, 2 for invalid input.",
        allow_abbrev=False, argument_default=argparse.SUPPRESS,
    )
    parser.add_argument("--json", action="store_true", help="write a JSON report")
    parser.add_argument("--suite", metavar="FILE", help="load a JSON object containing cases")
    parser.add_argument("--exit-code", type=int, help="expected status (default 0)")
    parser.add_argument("--timeout", type=float, help="seconds per case (default 5, max 300)")
    parser.add_argument("--max-bytes", type=int, help="per stream (default 1048576, max 8388608)")
    parser.add_argument("--format", choices=FORMATS, help="stdout check (default any)")
    parser.add_argument("--key", action="append", dest="keys", metavar="KEY",
                        help="required top-level stdout field, repeatable")
    parser.add_argument("--stderr", choices=STDERR, help="stderr check (default any)")
    parser.add_argument("--error-key", help="require this top-level field in a stderr JSON object")
    args = vars(parser.parse_args(flags))
    args.pop("json", None)
    if "suite" in args:
        if argv is not None or len(args) != 1:
            raise Invalid("use --suite only with optional --json")
        return read_suite(args["suite"])
    if not argv:
        raise Invalid("provide a command after -- or use --suite FILE")
    return [check_case(dict(args, argv=argv), 1)]


def drain(pipe, name, limit, results):
    # Stop at the first excess byte, including on an endless line without LF.
    data = bytearray()
    try:
        with pipe:
            while chunk := pipe.read(min(65536, limit + 1 - len(data))):
                data.extend(chunk)
                if len(data) > limit:
                    results.put((name, None, f"{name} exceeded {limit} bytes"))
                    return
    except OSError:
        results.put((name, None, f"cannot read {name}"))
        return
    results.put((name, data, None))


def capture(case):
    # A separate reader for each stream also works with Windows anonymous pipes.
    deadline = time.monotonic() + case["timeout"]
    platform = (dict(creationflags=subprocess.CREATE_NO_WINDOW) if os.name == "nt"
                else dict(start_new_session=True))
    try:
        child = subprocess.Popen(case["argv"], stdin=subprocess.PIPE, bufsize=0,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, **platform)
    except FileNotFoundError:
        return None, {}, "program not found"
    except PermissionError:
        return None, {}, "permission denied launching program"
    except (OSError, ValueError, subprocess.SubprocessError):
        return None, {}, "cannot launch program"

    results = queue.Queue()
    streams = {}
    try:
        # Windows NUL can report isatty() == True. A closed pipe always gives EOF.
        child.stdin.close()
        for name in ("stdout", "stderr"):
            threading.Thread(target=drain, daemon=True,
                             args=(getattr(child, name), name, case["max_bytes"], results)).start()
        while len(streams) < 2:
            name, data, issue = results.get(timeout=max(0, deadline - time.monotonic()))
            if issue:
                return None, {}, issue
            streams[name] = data
        status = child.wait(timeout=max(0, deadline - time.monotonic()))
        return status, streams, None
    except (queue.Empty, subprocess.TimeoutExpired):
        return None, {}, f"timeout after {case['timeout']} seconds"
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


def validate_json(data, keys, *, stderr=False, ndjson=False):
    source = "stderr" if stderr else "stdout"
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return f"{source} is not UTF-8"
    lines = text.removesuffix("\n").split("\n") if ndjson else [text]
    for i, line in enumerate(lines, 1):
        where = f"{source} line {i}" if ndjson else source
        try:
            value = parse_json(line)
        except (ValueError, RecursionError):
            return f"{where} needs valid JSON with unique keys"
        if (ndjson or keys) and not isinstance(value, dict):
            return f"{where} needs a JSON object"
        for field, key in enumerate(keys, 1):
            if key not in value:
                return f"{where} missing required key #{field}"
    return None


def run(case, number):
    status, streams, issue = capture(case)
    issues = []
    if issue:
        issues.append(issue)
    else:
        if status != case["exit_code"]:
            issues.append(f"expected exit {case['exit_code']}, got {status}")
        out, err = streams["stdout"], streams["stderr"]
        fmt = case["format"]
        if fmt == "empty" and out:
            issues.append("expected empty stdout")
        if fmt in ("json", "ndjson"):
            issue = validate_json(out, case["keys"], ndjson=fmt == "ndjson")
            if issue:
                issues.append(issue)
        if case["stderr"] == "empty" and err:
            issues.append("expected empty stderr")
        if case["stderr"] == "nonempty" and not err:
            issues.append("expected nonempty stderr")
        if case["error_key"] is not None:
            issue = validate_json(err, [case["error_key"]], stderr=True)
            if issue:
                issues.append(issue)
    return dict(case=number, ok=not issues, exit_code=status, issues=issues)


def main(args):
    split = args.index("--") if "--" in args else len(args)
    flags = args[:split]
    command = args[split + 1:] if split < len(args) else None
    machine = "--json" in flags
    try:
        cases = options(flags, command)
    except Invalid as exc:
        if machine:
            print(json.dumps(dict(ok=False, cases=[], error=str(exc))))
        else:
            print(f"ERROR - {exc}", file=sys.stderr)
        return 2
    rows = [run(case, i) for i, case in enumerate(cases, 1)]
    ok = all(row["ok"] for row in rows)
    if machine:
        print(json.dumps(dict(ok=ok, cases=rows)))
    else:
        for row in rows:
            status = "PASS" if row["ok"] else "FAIL"
            detail = ", ".join(row["issues"]) or f"exit {row['exit_code']}"
            print(f"{status} #{row['case']} - {detail}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
