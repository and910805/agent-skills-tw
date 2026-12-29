"""Prepare, grade and compare local evaluation records. No agent invocation or network I/O."""

import argparse
import hashlib
import json
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path


class InvalidInput(ValueError):
    """Keep the original message for JSON consumers, including in Chinese mode."""

    def __init__(self, message, zh_tw):
        super().__init__(message)
        self.zh_tw = zh_tw


def error_zh_tw(error):
    if isinstance(error, InvalidInput):
        return error.zh_tw
    if isinstance(error, json.JSONDecodeError):
        return f"第 {error.lineno} 行第 {error.colno} 欄的 JSON 格式有誤。"
    if isinstance(error, UnicodeDecodeError):
        return "請使用 UTF-8 編碼的 JSON 檔案。"
    if isinstance(error, FileExistsError):
        return f"輸出檔 {error.filename} 已存在，請指定新檔名。"
    if isinstance(error, FileNotFoundError):
        return f"找不到檔案或目錄 {error.filename}。"
    if isinstance(error, PermissionError):
        return f"沒有權限存取 {error.filename}。"
    if isinstance(error, OSError):
        return f"無法讀寫檔案 {error.filename or ''}（錯誤代碼 {error.errno}）。"
    if isinstance(error, RecursionError):
        return "JSON 巢狀層級過深。"
    return "無法解析 JSON 數值，請檢查數字格式與長度。"


def unique_object(items):
    result = {}
    for key, value in items:
        if key in result:
            raise InvalidInput(f"duplicate JSON key {key!r}", f"JSON 中的鍵 {key!r} 重複出現。")
        result[key] = value
    return result


def invalid_constant(value):
    raise InvalidInput(f"invalid JSON constant {value!r}", f"JSON 不接受常數 {value!r}。")


def parse(text):
    return json.loads(text, object_pairs_hook=unique_object, parse_float=Decimal,
                      parse_constant=invalid_constant)


def read(path):
    return parse(path.read_text(encoding="utf-8-sig"))


def require_fields(obj, names, where):
    if not isinstance(obj, dict) or set(obj) != set(names.split()):
        location = {"plan": "試驗計畫", "sheet": "試驗紀錄檔"}.get(where, where)
        raise InvalidInput(f"{where} requires exactly these fields: {names}",
                           f"{location} 必須包含且只能包含這些欄位：{names}。")


def label(value):
    return isinstance(value, str) and value.isprintable() and value.strip() == value and value


def load_plan(path):
    plan = read(path)
    require_fields(plan, "baseline candidate trials tasks", "plan")
    arms = (plan["baseline"], plan["candidate"])
    if not all(map(label, arms)) or arms[0] == arms[1]:
        raise InvalidInput("baseline and candidate must be distinct nonempty labels",
                           "baseline 和 candidate 必須是兩個不同的非空白版本名稱。")
    tasks = plan["tasks"]
    if not isinstance(tasks, dict) or not tasks or not all(
        label(k) and isinstance(v, str) and v.strip() for k, v in tasks.items()
    ):
        raise InvalidInput("tasks must map task labels to nonempty instructions",
                           "tasks 至少要有一道題目，每個題號都要對應到非空白的指令。")
    if type(plan["trials"]) is not int or plan["trials"] < 1:
        raise InvalidInput("trials must be a positive integer", "trials 必須是正整數。")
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
        raise InvalidInput("response must be a string or null", "response 必須是字串或 null。")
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
        raise InvalidInput("sheet belongs to a different plan", "這份紀錄與指定的試驗計畫不符。")
    if grading:
        expected = sheet["expected"]
        if not isinstance(expected, dict) or expected.keys() != plan["tasks"].keys():
            raise InvalidInput("expected must specify exactly the tasks in the plan",
                               "expected 的題號必須與試驗計畫中的題號完全一致。")
        for task, spec in expected.items():
            if isinstance(spec, dict) and len(spec) == 1:
                if "json" in spec or isinstance(spec.get("exact"), str):
                    continue
            raise InvalidInput(f"{task}: specify either exact text or a json value",
                               f"題目 {task} 請擇一指定 exact 文字或 json 值。")
    if not isinstance(sheet["runs"], list):
        raise InvalidInput("runs must be an array", "runs 必須是陣列。")
    index = {}
    score_field = "response" if grading else "passed"
    for i, row in enumerate(sheet["runs"]):
        where = f"runs[{i}]"
        require_fields(row, f"task trial version {score_field} tokens cost_usd_micros", where)
        task, trial, arm = row["task"], row["trial"], row["version"]
        if not isinstance(task, str) or task not in plan["tasks"]:
            raise InvalidInput(f"{where}: unknown task", f"{where} 的題號不在試驗計畫中。")
        if type(trial) is not int or not 1 <= trial <= plan["trials"]:
            raise InvalidInput(f"{where}: invalid trial",
                               f"{where} 的 trial 必須是 1 到 {plan['trials']} 之間的整數。")
        if arm not in (plan["baseline"], plan["candidate"]):
            raise InvalidInput(f"{where}: unknown version", f"{where} 的版本不在試驗計畫中。")
        key = task, trial, arm
        if key in index:
            raise InvalidInput(f"{where}: duplicate run {key!r}", f"{where} 的試驗紀錄 {key!r} 重複。")
        if grading:
            row["passed"] = grade_response(expected[task], row.pop("response"))
        if row["passed"] is not None and type(row["passed"]) is not bool:
            raise InvalidInput(f"{where}: passed must be true, false or null",
                               f"{where} 的 passed 必須是 true、false 或 null。")
        for field in ("tokens", "cost_usd_micros"):
            value = row[field]
            if value is not None and (type(value) is not int or value < 0):
                raise InvalidInput(f"{where}: {field} must be a nonnegative integer or null",
                                   f"{where} 的 {field} 必須是非負整數或 null。")
        index[key] = row
    return index


def totals(pairs, field):
    measured = [(a[field], b[field]) for a, b in pairs if None not in (a[field], b[field])]
    base = sum(x for x, _ in measured)
    new = sum(y for _, y in measured)
    return dict(pairs=len(measured), baseline=base if measured else None,
                candidate=new if measured else None, delta=new - base if measured else None)


def compare(plan, index, args, *, zh=False):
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
        failed.append(f"有 {len(missing)} 組配對缺少評分。" if zh else f"{len(missing)} incomplete pairs")
    if len(regressions) > args.max_regressions:
        failed.append(f"退步案例超過 {args.max_regressions} 組。" if zh else
                      f"regressions exceed {args.max_regressions}")
    if n and report["passed"]["candidate"] * 100 < args.min_pass_pct * n:
        failed.append(f"新版通過率低於 {args.min_pass_pct}%。" if zh else
                      f"candidate pass rate below {args.min_pass_pct}%")
    for field, limit in (("tokens", args.max_extra_tokens),
                         ("cost_usd_micros", args.max_extra_cost_usd_micros)):
        if limit is not None:
            metric = report[field]
            name = "token 用量" if field == "tokens" else "費用"
            unit = " 個 token" if field == "tokens" else " 微美元"
            if metric["pairs"] < report["expected_pairs"]:
                failed.append(f"{name}紀錄不完整。" if zh else f"{field} incomplete")
            elif metric["delta"] > limit:
                failed.append(f"{name}增加超過 {limit}{unit}。" if zh else f"{field} increase exceeds {limit}")
    report.update(ok=not failed, failures=failed)
    return report


def render(report, *, zh=False):
    if "graded" in report:
        if zh:
            return f"已評分 {report['graded']}/{report['runs']} 筆試驗紀錄，結果寫入 {report['output']}"
        return f"Graded {report['graded']}/{report['runs']} runs in {report['output']}"
    if "output" in report:
        if zh:
            return f"已在 {report['output']} 建立 {report['runs']} 筆空白試驗紀錄。"
        return f"Prepared {report['runs']} runs in {report['output']}"
    labels = {
        "passed": "通過次數", "pass_pct": "通過率", "tokens": "token 用量",
        "cost_usd_micros": "費用（微美元）", "regressions": "退步", "gains": "進步",
        "both_failed": "兩版皆失敗", "missing": "缺少評分",
    } if zh else {}
    state = ("通過" if report["ok"] else "未通過") if zh else ("PASS" if report["ok"] else "FAIL")
    paired = "已配對" if zh else "paired"
    lines = [f"{state}  {report['baseline']} -> {report['candidate']}  "
             f"{paired} {report['paired']}/{report['expected_pairs']}"]
    for field in ("passed", "pass_pct", "tokens", "cost_usd_micros"):
        values = report[field]
        count = values.get("pairs", report["paired"])
        unit = (" 個百分點" if zh else " pp") if field == "pass_pct" else ""
        percent = "%" if zh and field == "pass_pct" else ""
        result = "無可用資料" if zh else "unavailable"
        if count:
            result = (f"{values['baseline']}{percent} -> {values['candidate']}{percent} "
                      f"({values['delta']:+}{unit})")
        coverage = f"{count} 組配對" if zh else f"{count} pairs"
        lines.append(f"{labels.get(field, field)} [{coverage}]  {result}")
    for group in ("regressions", "gains", "both_failed", "missing"):
        lines.append(f"{labels.get(group, group)} ({len(report[group])})")
        for row in report[group]:
            suffix = "  " + ", ".join(row["versions"]) if "versions" in row else ""
            trial = f"第 {row['trial']} 次" if zh else f"trial {row['trial']}"
            lines.append(f"  {row['task']}  {trial}{suffix}")
    prefix = "未達門檻：" if zh else "Gate failed: "
    lines.extend(prefix + reason for reason in report["failures"])
    return "\n".join(lines)


def nonnegative(value):
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("expected a nonnegative integer")
    return number


def nonnegative_zh_tw(value):
    try:
        return nonnegative(value)
    except (ValueError, argparse.ArgumentTypeError):
        raise argparse.ArgumentTypeError("請輸入非負整數。") from None


def percentage_zh_tw(value):
    number = nonnegative_zh_tw(value)
    if number > 100:
        raise argparse.ArgumentTypeError("請輸入 0 到 100 之間的整數。")
    return number


def main():
    # Select the help language before argparse handles the global or subcommand help.
    language = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    option = language.add_argument("--lang", choices=("en", "zh-TW"), default="en")
    zh = language.parse_known_args()[0].lang == "zh-TW"
    if zh:
        sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    option.help = "在子命令前指定顯示語言（預設為英文）" if zh else "display language (default: en)"
    parser = argparse.ArgumentParser(
        parents=[language], add_help=not zh, allow_abbrev=False,
        description=("在本機建立試驗紀錄、評分並配對比較兩個版本。不呼叫代理，也不連網。" if zh else __doc__),
        epilog=("結束碼 0 表示成功，1 表示未達門檻，2 表示輸入或檔案讀寫錯誤。" if zh else
                "Exit 0 success, 1 unmet gate, 2 invalid input or I/O error."))
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare", add_help=not zh,
                               help="建立空白評分紀錄檔" if zh else "create a new blank score sheet")
    grade = commands.add_parser("grade", add_help=not zh,
                                help="依完整文字或 JSON 值替已儲存的回覆評分" if zh else
                                     "score saved responses by exact text or JSON value")
    check = commands.add_parser("compare", add_help=not zh,
                                help="比較配對結果並檢查門檻" if zh else "compare matched runs and enforce gates")
    if zh:
        for cmd in (parser, prep, grade, check):
            cmd.add_argument("-h", "--help", action="help", help="顯示說明後結束")
    for cmd in (prep, grade, check):
        cmd.add_argument("plan", type=Path, help="試驗計畫 JSON 檔" if zh else "experiment plan JSON")
        cmd.add_argument("--json", action="store_true",
                         help="以 JSON 輸出報告" if zh else "print the report as JSON")
    grade.add_argument("responses", type=Path, help="含標準答案與回覆的 JSON 紀錄檔" if zh else
                       "JSON sheet of expected values and responses")
    for cmd in (prep, grade):
        cmd.add_argument("--out", type=Path, required=True,
                         help="新 JSON 檔案的路徑，不覆寫既有檔案" if zh else "new JSON file, never overwritten")
    check.add_argument("sheet", type=Path, help="由 prepare 或 grade 產生並已評分的 JSON 紀錄檔" if zh else
                       "scored JSON file from prepare or grade")
    localize_numbers = zh and "--json" not in sys.argv[1:]
    count = nonnegative_zh_tw if localize_numbers else nonnegative
    check.add_argument("--max-regressions", type=count, default=0,
                       help="允許由通過轉為失敗的配對組數（預設為 0）" if zh else
                            "allowed pass-to-fail pairs (default 0)")
    check.add_argument("--min-pass-pct", type=percentage_zh_tw if localize_numbers else int,
                       choices=range(101), metavar="0..100", default=0,
                       help="新版通過率下限，單位為百分比（預設為 0）" if zh else
                            "minimum candidate pass percentage (default 0)")
    check.add_argument("--max-extra-tokens", type=count,
                       help="token 總用量增幅上限（個）" if zh else "maximum total token increase")
    check.add_argument("--max-extra-cost-usd-micros", type=count,
                       help="總費用增額上限，單位為百萬分之一美元" if zh else
                            "maximum total cost increase in millionths of one US dollar")
    args = parser.parse_args()
    zh = zh and not args.json
    try:
        plan, digest = load_plan(args.plan)
        if args.command == "prepare":
            result = prepare(plan, digest, args.out)
        elif args.command == "grade":
            rows = list(index_runs(plan, digest, args.responses, grading=True).values())
            result = write_sheet(digest, rows, args.out)
            result["graded"] = sum(row["passed"] is not None for row in rows)
        else:
            result = compare(plan, index_runs(plan, digest, args.sheet), args, zh=zh)
        print(json.dumps(result, ensure_ascii=False) if args.json else render(result, zh=zh))
        return 0 if result.get("ok", True) else 1
    except (ValueError, OSError, InvalidOperation, RecursionError) as error:
        if args.json:
            print(json.dumps({"error": str(error)}), file=sys.stderr)
        elif zh:
            print(f"錯誤：{error_zh_tw(error)}", file=sys.stderr)
        else:
            print(f"Error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
