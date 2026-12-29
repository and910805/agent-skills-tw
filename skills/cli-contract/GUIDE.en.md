# Verify a command-line interface

[繁體中文](GUIDE.zh-TW.md) · **English** · [Skill overview](SKILL.md)

Confirm the expected exit code, the stdout format on success, and the stderr format on failure. Run only programs and test suites you trust. Child processes inherit the current directory, environment variables, and user permissions. They can still access the network and write files.

## Run the checks

Use Python 3.11 or later. The checker uses only the standard library. Run these examples from the skill directory. On Linux, you can use `python3` in place of `python`.

```sh
python scripts/contract.py --lang en --format json --key ok --stderr empty -- python -c "import json; print(json.dumps(dict(ok=True)))"
python scripts/contract.py --lang en --json --suite examples/suite.json
```

The `--lang` option controls the checker's display language. For a single case, put the program and its arguments after `--`. For a suite, copy the [example](examples/suite.json) and keep `cases` as the only top-level field. Each case has an `argv` array of strings. If its first item is `{python}`, the checker uses its own Python interpreter. The checker validates the entire suite before running the cases in order. The file can be up to 1 MiB and must contain 1 to 100 cases.

| Single-case option | Suite field | What it checks |
| --- | --- | --- |
| `--exit-code` | `exit_code` | Expected exit code. Defaults to 0. |
| `--timeout` | `timeout` | Seconds per case. Defaults to 5. Must be greater than 0 and at most 300. |
| `--max-bytes` | `max_bytes` | Byte limit applied separately to stdout and stderr. Defaults to 1 MiB, with a maximum of 8 MiB. |
| `--format` | `format` | Stdout format. Choose `any` (default), `empty`, `json`, or `ndjson`. |
| `--key` | `keys` | Required top-level field in JSON or NDJSON. Repeat the option or supply an array of strings in the suite. Only field presence is checked. |
| `--stderr` | `stderr` | Choose `any` (default), `empty`, or `nonempty`. Whitespace counts as output. |
| `--error-key` | `error_key` | Require stderr to contain a JSON object with the specified top-level field. |

JSON must be UTF-8. The checker rejects duplicate keys, NaN, and Infinity. NDJSON must contain at least one line, with one object per line and no blank lines. Every object must have all required fields.

## Interpret the results

The checker exits with `0` when all cases pass, `1` when a check fails or a program cannot start, and `2` for invalid options or suite files. Add `--json` to get a report with `ok` and `cases`. Locate failures by case, line, and required field number, all counted from 1. Reports omit commands, arguments, and captured output. Keep credentials off the command line because the system can expose them.

The child sees EOF immediately on stdin. The checker pipes stdout and stderr, with no interactive terminal. If a case times out or exceeds an output limit, the checker terminates the child's process group on POSIX. On Windows it terminates only the direct child. Avoid commands that start long-running background processes.
