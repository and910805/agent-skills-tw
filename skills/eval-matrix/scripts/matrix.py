"""Prepare, grade and compare local evaluation records. No agent invocation or network I/O."""

import argparse
import hashlib
import json
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path


def unique_object(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def invalid_constant(value):
    raise ValueError(f"invalid JSON constant {value!r}")


def parse(text):
    return json.loads(text, object_pairs_hook=unique_object, parse_float=Decimal,
                      parse_constant=invalid_constant)


def read(path):
    return parse(path.read_text(encoding="utf-8-sig"))


def require_fields(obj, names, where):
    if not isinstance(obj, dict) or set(obj) != set(names.split()):
        raise ValueError(f"{where} requires exactly these fields: {names}")


def label(value):
    return isinstance(value, str) and value.isprintable() and value.strip() == value and value


def load_plan(path):
    plan = read(path)
    require_fields(plan, "baseline candidate trials tasks", "plan")
    arms = (plan["baseline"], plan["candidate"])
    if not all(map(label, arms)) or arms[0] == arms[1]:
        raise ValueError("baseline and candidate must be distinct nonempty labels")
    tasks = plan["tasks"]
    if not isinstance(tasks, dict) or not tasks or not all(
        label(k) and isinstance(v, str) and v.strip() for k, v in tasks.items()
    ):
        raise ValueError("tasks must map task labels to nonempty instructions")
    if type(plan["trials"]) is not int or plan["trials"] < 1:
        raise ValueError("trials must be a positive integer")
    encoded = json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()
    return plan, hashlib.sha256(encoded).hexdigest()


def schedule(plan):
    """Alternate which version goes first across tasks and repeats."""
    arms = (plan["baseline"], plan["candidate"])
    for trial in range(1, plan["trials"] + 1):
        for i, task in enumerate(sorted(plan["tasks"])):
            yield task, trial, arms if (i + trial) % 2 else arms[::-1]


def prepare(plan, digest, path):
    runs = [
        dict(task=task, trial=trial, version=arm, passed=None, tokens=None, cost_usd_micros=None)
        for task, trial, arms in schedule(plan)
        for arm in arms
    ]
    return write_sheet(digest, runs, path)


def write_sheet(digest, runs, path):
    content = json.dumps(dict(plan_sha256=digest, runs=runs), indent=2, ensure_ascii=False)
    with path.open("x", encoding="utf-8") as target:
        target.write(content + "\n")
    return {"output": str(path), "runs": len(runs)}


def json_equal(a, b):
    """JSON numbers compare by value, but booleans are not numbers."""
    if isinstance(a, dict):
        return (isinstance(b, dict) and a.keys() == b.keys()
                and all(json_equal(a[k], b[k]) for k in a))
    if isinstance(a, list):
        return (isinstance(b, list) and len(a) == len(b)
                and all(json_equal(x, y) for x, y in zip(a, b)))
    return isinstance(a, bool) == isinstance(b, bool) and a == b


def grade_response(spec, text):
    if text is None:
        return None
    if not isinstance(text, str):
        raise ValueError("response must be a string or null")
    if "exact" in spec:
        return text == spec["exact"]
    try:
        return json_equal(parse(text), spec["json"])
    except (ValueError, InvalidOperation, RecursionError):
        return False


def index_runs(plan, digest, path, grading=False):
    sheet = read(path)
    require_fields(sheet, "plan_sha256 runs expected" if grading else "plan_sha256 runs", "sheet")
    if sheet["plan_sha256"] != digest:
        raise ValueError("sheet belongs to a different plan")
    if grading:
        expected = sheet["expected"]
        if not isinstance(expected, dict) or expected.keys() != plan["tasks"].keys():
            raise ValueError("expected must specify exactly the tasks in the plan")
        for task, spec in expected.items():
            if isinstance(spec, dict) and len(spec) == 1:
                if "json" in spec or isinstance(spec.get("exact"), str):
                    continue
            raise ValueError(f"{task}: specify either exact text or a json value")
    if not isinstance(sheet["runs"], list):
        raise ValueError("runs must be an array")
    index = {}
    score_field = "response" if grading else "passed"
    for i, row in enumerate(sheet["runs"]):
        where = f"runs[{i}]"
        require_fields(row, f"task trial version {score_field} tokens cost_usd_micros", where)
        task, trial, arm = row["task"], row["trial"], row["version"]
        if not isinstance(task, str) or task not in plan["tasks"]:
            raise ValueError(f"{where}: unknown task")
        if type(trial) is not int or not 1 <= trial <= plan["trials"]:
            raise ValueError(f"{where}: invalid trial")
        if arm not in (plan["baseline"], plan["candidate"]):
            raise ValueError(f"{where}: unknown version")
        key = task, trial, arm
        if key in index:
            raise ValueError(f"{where}: duplicate run {key!r}")
        if grading:
            row["passed"] = grade_response(expected[task], row.pop("response"))
        if row["passed"] is not None and type(row["passed"]) is not bool:
            raise ValueError(f"{where}: passed must be true, false or null")
        for field in ("tokens", "cost_usd_micros"):
            value = row[field]
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError(f"{where}: {field} must be a nonnegative integer or null")
        index[key] = row
    return index


def totals(pairs, field):
    measured = [(a[field], b[field]) for a, b in pairs if None not in (a[field], b[field])]
    base = sum(x for x, _ in measured)
    new = sum(y for _, y in measured)
    return dict(pairs=len(measured), baseline=base if measured else None,
                candidate=new if measured else None, delta=new - base if measured else None)


def compare(plan, index, args):
    pairs, missing, regressions, gains, both_failed = [], [], [], [], []
    for task, trial, _ in schedule(plan):
        key = dict(task=task, trial=trial)
        arms = (plan["baseline"], plan["candidate"])
        absent = [arm for arm in arms if index.get((task, trial, arm), {}).get("passed") is None]
        if absent:
            missing.append(dict(**key, versions=absent))
            continue
        base, new = (index[task, trial, arm] for arm in arms)
        pairs.append((base, new))
        if base["passed"] != new["passed"]:
            (gains if new["passed"] else regressions).append(key)
        elif not new["passed"]:
            both_failed.append(key)

    n = len(pairs)
    report = dict(baseline=plan["baseline"], candidate=plan["candidate"],
                  expected_pairs=n + len(missing), paired=n, missing=missing,
                  regressions=regressions, gains=gains, both_failed=both_failed)
    for field in ("passed", "tokens", "cost_usd_micros"):
        report[field] = totals(pairs, field)
    report["pass_pct"] = {
        k: round(report["passed"][k] * 100 / n, 3) if n else None
        for k in ("baseline", "candidate", "delta")
    }
    failed = []
    if missing:
        failed.append(f"{len(missing)} incomplete pairs")
    if len(regressions) > args.max_regressions:
        failed.append(f"regressions exceed {args.max_regressions}")
    if n and report["passed"]["candidate"] * 100 < args.min_pass_pct * n:
        failed.append(f"candidate pass rate below {args.min_pass_pct}%")
    for field, limit in (("tokens", args.max_extra_tokens),
                         ("cost_usd_micros", args.max_extra_cost_usd_micros)):
        if limit is not None:
            metric = report[field]
            if metric["pairs"] < report["expected_pairs"]:
                failed.append(f"{field} incomplete")
            elif metric["delta"] > limit:
                failed.append(f"{field} increase exceeds {limit}")
    report.update(ok=not failed, failures=failed)
    return report


def render(report):
    if "graded" in report:
        return f"Graded {report['graded']}/{report['runs']} runs in {report['output']}"
    if "output" in report:
        return f"Prepared {report['runs']} runs in {report['output']}"
    state = "PASS" if report["ok"] else "FAIL"
    lines = [f"{state}  {report['baseline']} -> {report['candidate']}  "
             f"paired {report['paired']}/{report['expected_pairs']}"]
    for field in ("passed", "pass_pct", "tokens", "cost_usd_micros"):
        values = report[field]
        count = values.get("pairs", report["paired"])
        unit = " pp" if field == "pass_pct" else ""
        result = (f"{values['baseline']} -> {values['candidate']} "
                  f"({values['delta']:+}{unit})") if count else "unavailable"
        lines.append(f"{field} [{count} pairs]  {result}")
    for group in ("regressions", "gains", "both_failed", "missing"):
        lines.append(f"{group} ({len(report[group])})")
        for row in report[group]:
            suffix = "  " + ", ".join(row["versions"]) if "versions" in row else ""
            lines.append(f"  {row['task']}  trial {row['trial']}{suffix}")
    lines.extend(f"Gate failed: {reason}" for reason in report["failures"])
    return "\n".join(lines)


def nonnegative(value):
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("expected a nonnegative integer")
    return number


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, epilog="Exit 0 success, 1 unmet gate, 2 invalid input or I/O error.")
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare", help="create a new blank score sheet")
    grade = commands.add_parser("grade", help="score saved responses by exact text or JSON value")
    check = commands.add_parser("compare", help="compare matched runs and enforce gates")
    for cmd in (prep, grade, check):
        cmd.add_argument("plan", type=Path, help="experiment plan JSON")
        cmd.add_argument("--json", action="store_true", help="print the report as JSON")
    grade.add_argument("responses", type=Path, help="JSON sheet of expected values and responses")
    for cmd in (prep, grade):
        cmd.add_argument("--out", type=Path, required=True, help="new JSON file, never overwritten")
    check.add_argument("sheet", type=Path, help="scored JSON file from prepare or grade")
    check.add_argument("--max-regressions", type=nonnegative, default=0,
                       help="allowed pass-to-fail pairs (default 0)")
    check.add_argument("--min-pass-pct", type=int, choices=range(101), metavar="0..100",
                       default=0, help="minimum candidate pass percentage (default 0)")
    check.add_argument("--max-extra-tokens", type=nonnegative, help="maximum total token increase")
    check.add_argument("--max-extra-cost-usd-micros", type=nonnegative,
                       help="maximum total cost increase in millionths of one US dollar")
    args = parser.parse_args()
    try:
        plan, digest = load_plan(args.plan)
        if args.command == "prepare":
            result = prepare(plan, digest, args.out)
        elif args.command == "grade":
            rows = list(index_runs(plan, digest, args.responses, grading=True).values())
            result = write_sheet(digest, rows, args.out)
            result["graded"] = sum(row["passed"] is not None for row in rows)
        else:
            result = compare(plan, index_runs(plan, digest, args.sheet), args)
        print(json.dumps(result, ensure_ascii=False) if args.json else render(result))
        return 0 if result.get("ok", True) else 1
    except (ValueError, OSError, InvalidOperation, RecursionError) as error:
        print(json.dumps({"error": str(error)}) if args.json else f"Error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
