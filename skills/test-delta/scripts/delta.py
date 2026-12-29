#!/usr/bin/env python3
"""Compare two local JUnit XML reports. Omit stack traces and captured logs."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

BAD = {"failed", "error"}
CHANGE_ZH = {
    "new_failure": "新增失敗", "still_failing": "持續失敗", "now_skipped": "改為跳過",
    "missing": "缺少案例", "fixed": "已修復", "added": "新增案例", "resumed": "恢復執行",
}
STATE_ZH = {"passed": "通過", "failed": "失敗", "error": "錯誤", "skipped": "跳過", None: "-"}


def tag(element):
    return element.tag.rsplit("}", 1)[-1]


def load_cases(path, *, zh=False):
    with path.open("rb") as stream:
        content = stream.read(32 * 1024 * 1024 + 1)
    if len(content) > 32 * 1024 * 1024:
        raise ValueError("報告超過 32 MiB，請拆成較小的報告分別比較。" if zh else
                         "Report exceeds 32 MiB. Compare smaller reports separately.")
    text = content.decode("utf-8-sig")
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise ValueError("請使用不含 DTD 或自訂實體的 JUnit XML。" if zh else
                         "Expected plain JUnit XML without DTDs or custom entities.")
    root = ET.fromstring(text)
    if tag(root) not in {"testsuites", "testsuite"}:
        raise ValueError("根元素必須是 <testsuite> 或 <testsuites>。" if zh else
                         "Expected <testsuite> or <testsuites> root.")
    result = {}
    pending = [(root, ())]
    while pending:
        node, suite = pending.pop()
        if tag(node) == "testsuite":
            suite += (node.get("name", ""),)
        if tag(node) in {"testsuites", "testsuite"}:
            pending.extend((child, suite) for child in node)
            continue
        if tag(node) != "testcase":
            continue
        name = node.get("name", "")
        if not name.strip():
            raise ValueError("有測試案例缺少名稱。" if zh else "A testcase has no name.")
        key = (suite, node.get("classname", ""), name)
        if key in result:
            raise ValueError("測試套件、類別與案例名稱的組合重複，請分開比較各分片或重試結果。" if zh else
                             "Duplicate suite / class / case name. Separate shards or retries.")
        kinds = {tag(child) for child in node}
        if "error" in kinds:
            state = "error"
        elif "failure" in kinds:
            state = "failed"
        elif "skipped" in kinds:
            state = "skipped"
        else:
            state = "passed"
        result[key] = state
    if not result:
        raise ValueError("找不到測試案例，請檢查報告產生工具與測試篩選條件。" if zh else
                         "No test cases found. Check the reporter and test filters.")
    return result


def classify(old, new):
    if new is None:
        return "missing"
    if new in BAD:
        return "still_failing" if old in BAD else "new_failure"
    if new == "skipped" and old != "skipped":
        return "now_skipped"
    if old in BAD:
        return "fixed"
    if old is None:
        return "added"
    if old == "skipped" and new == "passed":
        return "resumed"
    return "unchanged"


def compare(before, after, strict):
    rows = []
    totals = Counter()
    for key in sorted(before.keys() | after.keys()):
        old, new = before.get(key), after.get(key)
        label = classify(old, new)
        totals[label] += 1
        if label != "unchanged":
            suite, klass, name = key
            rows.append({"change": label, "suite": list(suite), "class": klass,
                         "case": name, "before": old, "after": new})
    blocked = {"new_failure", "missing", "now_skipped"}
    if strict:
        blocked.add("still_failing")
    reasons = sorted(key for key in blocked if totals[key])
    return {
        "before": dict(Counter(before.values())), "after": dict(Counter(after.values())),
        "totals": dict(totals), "blocked_by": reasons, "changes": rows,
    }


def main():
    # Read the language before argparse handles --help.
    language = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    option = language.add_argument("--lang", choices=("en", "zh-TW"), default="en")
    zh = language.parse_known_args()[0].lang == "zh-TW"
    if zh:
        sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    option.help = "顯示語言（預設為英文）" if zh else "display language (default: en)"
    parser = argparse.ArgumentParser(parents=[language], add_help=not zh, description=(
        "比較兩份本機 JUnit XML 報告，省略堆疊追蹤與執行日誌。" if zh else __doc__))
    if zh:
        parser.add_argument("-h", "--help", action="help", help="顯示說明後結束")
    parser.add_argument("before", type=Path, help="基準 XML 報告" if zh else "baseline XML report")
    parser.add_argument("after", type=Path, help="目前的 XML 報告" if zh else "current XML report")
    parser.add_argument("--strict", action="store_true",
                        help="既有案例持續失敗時也判定為未通過" if zh else "also block on existing failures")
    parser.add_argument("--json", action="store_true",
                        help="以 JSON 輸出比較結果" if zh else "machine-readable result")
    args = parser.parse_args()
    zh = zh and not args.json
    reports = []
    for label, path in (("before", args.before), ("after", args.after)):
        try:
            reports.append(load_cases(path, zh=zh))
        except (ValueError, OSError, ET.ParseError) as exc:
            if zh:
                report = "基準報告" if label == "before" else "目前報告"
                detail = str(exc)
                if isinstance(exc, OSError):
                    detail = f"無法讀取檔案：{exc}"
                elif isinstance(exc, UnicodeDecodeError):
                    detail = "檔案必須使用 UTF-8 編碼。"
                elif isinstance(exc, ET.ParseError):
                    line, column = exc.position
                    detail = f"XML 格式有誤，請檢查第 {line} 行、第 {column + 1} 欄。"
                parser.error(f"{report}：{detail}")
            parser.error(f"{label}: {exc}")
    result = compare(*reports, args.strict)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        label = "測試案例數：" if zh else "Cases: "
        print(f"{label}{len(reports[0])} -> {len(reports[1])}")
        for row in result["changes"]:
            ident = [*row["suite"], row["class"], row["case"]]
            change, before, after = row["change"], row["before"], row["after"]
            if zh:
                change, before, after = CHANGE_ZH[change], STATE_ZH[before], STATE_ZH[after]
            width = 14 - len(change) if zh else 14
            print(f"{change:<{width}} {json.dumps(ident, ensure_ascii=False)}"
                  f"  {before or '-'} -> {after or '-'}")
        if zh:
            reasons = "、".join(CHANGE_ZH[key] for key in result["blocked_by"])
            print(f"檢查未通過：{reasons}" if reasons else "檢查結果：通過")
        else:
            print("Gate: " + (", ".join(result["blocked_by"]) or "pass"))
    return int(bool(result["blocked_by"]))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.exit(main())
