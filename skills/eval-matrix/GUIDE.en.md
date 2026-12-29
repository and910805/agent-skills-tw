# Compare two skill versions in paired trials

[繁體中文](GUIDE.zh-TW.md) · **English** · [Skill overview](SKILL.md)

Run these commands from the skill directory with Python 3.11 or later. The script uses only the standard library to prepare, grade, and analyze local records. It makes no model calls. Put `--lang en` before the subcommand. Keep the English plan and records together. The Chinese plan has a different digest.

## Try the synthetic example

```sh
python scripts/matrix.py --lang en compare examples/en/plan.json examples/en/runs.json
python scripts/matrix.py --lang en compare examples/en/plan.json examples/en/runs.json --min-pass-pct 90 --json
```

The example records two trials of each task per version. In `dedup`, remove duplicates from `chestnut, banana, chestnut` while preserving order. In `empty`, return an empty list as a JSON array. The first command reports four pairs. The pass rate rose from 50% to 75%, but both versions failed trial 2 of `empty`. The second command exits with code 1 because the candidate fell short of 90%.

## Set up an evaluation

1. Copy [plan.json](examples/en/plan.json) to `plan.json` in your working directory. Give two fixed versions distinct `baseline` and `candidate` labels. Set `trials` to the number of repetitions per task. In `tasks`, use a unique key for each task and describe the input and verifiable pass criteria in its value. Decide on thresholds in advance. Include representative cases and past failures.
2. Run `python scripts/matrix.py --lang en prepare plan.json --out runs.json`. It creates two records per task and trial, alternating which version goes first. It only writes to a new file. If the plan changes, prepare a fresh file because the script checks the plan digest.
3. Run each record in an independent environment with the same model, tool permissions, and input. Give the agent only the task and reserve the pass criteria for grading. You can fill in results from existing logs. Keep the original outputs for review.
4. Follow [runs.json](examples/en/runs.json) when entering results. Each combination of `task`, `trial`, and `version` must be unique. Set `passed` to `true` or `false`, leaving it `null` until graded. Record failures as well as successes. Use `tokens` for the total input and output token count and `cost_usd_micros` for the cost in millionths of a US dollar. Each must be a nonnegative integer or `null` if unknown.

## Grade saved responses against an answer key (optional)

```sh
python scripts/matrix.py --lang en grade examples/en/plan.json examples/en/responses.json --out graded.json --json
python scripts/matrix.py --lang en compare examples/en/plan.json graded.json
```

Use [responses.json](examples/en/responses.json) as a template. In a copy of the file from `prepare`, add a top-level `expected` object with one matching rule per task. Replace each record's `passed` field with a `response` string. If no response arrived, set `response` to `null` so `compare` can report the missing score.

- `{"exact":"chestnut, banana"}` requires an exact text match, including whitespace and line breaks.
- `{"json":[]}` parses the entire response as JSON and compares the resulting value. Object key order is irrelevant. Array order matters, and booleans are distinct from numbers. Invalid JSON and duplicate keys fail the check.

`grade` compares data without executing the responses. It writes a new file that keeps token counts and costs and omits the raw responses and answer key. A successful grading run exits with code 0 even if some answers failed. Use `compare` to enforce thresholds.

## Interpret results and apply thresholds

```sh
python scripts/matrix.py --lang en compare plan.json runs.json --max-regressions 0 --min-pass-pct 80 --max-extra-tokens 500 --max-extra-cost-usd-micros 10000 --json
```

- Each pair has equal weight. Only task and trial combinations with scores for both versions count. Inspect `missing` for incomplete pairs, `regressions` for passes that became failures, `gains` for failures that became passes, and `both_failed` for cases neither version passed.
- Each delta is the candidate value minus the baseline value. The pass-rate delta is measured in percentage points. Token and cost totals each use only those scored pairs with both measurements for that metric. Report each metric's pair count. A limit on the total increase in tokens or cost requires complete data for that metric across all expected pairs.
- By default, every pair must be complete and no passing case may regress. There is no minimum pass rate or usage cap by default. The thresholds above are examples. Report the reasons for any failed checks and identify the relevant tasks and trials. Keep conclusions from a small sample specific to those trials.
- Exit code `0` indicates success, `1` indicates missing scores or an unmet threshold, and `2` indicates an argument, data, or file error. Omit `--json` for a human-readable report.
