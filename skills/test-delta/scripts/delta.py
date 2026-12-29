#!/usr/bin/env python3
"""Compare two local JUnit XML reports. Omit stack traces and captured logs."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

BAD = {"failed", "error"}


def tag(element):
    return element.tag.rsplit("}", 1)[-1]


def load_cases(path):
    with path.open("rb") as stream:
        content = stream.read(32 * 1024 * 1024 + 1)
    if len(content) > 32 * 1024 * 1024:
        raise ValueError("Report exceeds 32 MiB. Compare smaller reports separately.")
    text = content.decode("utf-8-sig")
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise ValueError("Expected plain JUnit XML without DTDs or custom entities.")
    root = ET.fromstring(text)
    if tag(root) not in {"testsuites", "testsuite"}:
        raise ValueError("Expected <testsuite> or <testsuites> root.")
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
            raise ValueError("A testcase has no name.")
        key = (suite, node.get("classname", ""), name)
        if key in result:
            raise ValueError("Duplicate suite / class / case name. Separate shards or retries.")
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
        raise ValueError("No test cases found. Check the reporter and test filters.")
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path, help="baseline XML report")
    parser.add_argument("after", type=Path, help="current XML report")
    parser.add_argument("--strict", action="store_true", help="also block on existing failures")
    parser.add_argument("--json", action="store_true", help="machine-readable result")
    args = parser.parse_args()
    reports = []
    for label, path in (("before", args.before), ("after", args.after)):
        try:
            reports.append(load_cases(path))
        except (ValueError, OSError, ET.ParseError) as exc:
            parser.error(f"{label}: {exc}")
    result = compare(*reports, args.strict)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
        print(f"Cases: {len(reports[0])} -> {len(reports[1])}")
        for row in result["changes"]:
            ident = [*row["suite"], row["class"], row["case"]]
            print(f"{row['change']:14} {json.dumps(ident, ensure_ascii=False)}"
                  f"  {row['before'] or '-'} -> {row['after'] or '-'}")
        print("Gate: " + (", ".join(result["blocked_by"]) or "pass"))
    return int(bool(result["blocked_by"]))


if __name__ == "__main__":
    sys.exit(main())
