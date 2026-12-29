# Compare JUnit test reports

[繁體中文](GUIDE.zh-TW.md) · **English** · [Skill overview](SKILL.md)

Obtain JUnit XML reports for the baseline and current revisions. Confirm both runs cover the same CI job, platform, test filters, and shards. With only one report, you can describe that run, but you cannot tell when a problem first appeared.

Replace `<skill-dir>` with the directory containing this guide and supply the baseline report first. Omit `--json` for an English summary.

```sh
python "<skill-dir>/scripts/delta.py" --lang en before.xml after.xml --json
```

[delta.py](scripts/delta.py) matches tests by suite path, class, and test name. Try the [baseline example](examples/before.xml) and [current example](examples/after.xml) to see one fixed test and one newly added test.

- Report `new_failure`, `missing`, and `now_skipped` first. For missing tests, check for renames and changes to test discovery, the CI matrix, or sharding before attributing a cause.
- List `still_failing` and `fixed` separately. A previously failing test that now skips does not count as fixed. By default, only new failures, missing tests, and newly skipped tests block the check. Add `--strict` to block on persistent failures too.
- Exit code `0` means the comparison passed the selected rules. Code `1` means a change needs attention. Code `2` means the reports could not be compared. Investigate empty reports and duplicate test identifiers.
- Use standard UTF-8 JUnit XML reports up to 32 MiB each. The script determines the result from `error`, `failure`, and `skipped` elements that are direct children of `testcase`. Check the original reports for custom retry fields or renamed tests.
- Output omits error details and system logs. Test names may contain parameter values, so check them before sharing the results externally.

Include the baseline and current revisions, what blocked the check, and the smallest set of tests to rerun. If the runs differ in scope, explain the limitation before quoting pass rates.
