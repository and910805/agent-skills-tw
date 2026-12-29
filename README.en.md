[繁體中文](README.md) · **English**

# ![Agent Skills TW](docs/assets/agent-skills-tw.webp "A Taiwan blue magpie above a Git branch tracing the mountain ridges")

[![CI status](https://github.com/and910805/agent-skills-tw/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/and910805/agent-skills-tw/actions/workflows/check.yml)
[![Latest release](https://img.shields.io/github/v/release/and910805/agent-skills-tw?label=release)](https://github.com/and910805/agent-skills-tw/releases/latest)
[![MIT](https://img.shields.io/badge/license-MIT-147766)](LICENSE)

**Eight developer skills for Codex and Claude Code, in English and Traditional Chinese.** Ask your assistant which tests to run, what changed between CI runs, or how to describe a Git diff in a pull request. You can also run the Python tools directly from your terminal.

[Run the demo](#run-the-demo) · [Install the skills](#install-the-skills) · [Browse the skills](#browse-the-skills) · [Use in CI](#use-in-ci) · [Upgrade guide](UPGRADE.en.md)

## CI went from 2/3 to 4/4. How many tests did you fix?

**One failing test now passes. The fourth test is new.** In the shopping cart example, [`test-delta`](skills/test-delta/SKILL.md) matches tests across two JUnit XML reports by suite path, class, and test name.

| Test | [Previous run](skills/test-delta/examples/before.xml) | [Current run](skills/test-delta/examples/after.xml) | Change |
|---|---|---|---|
| `Price.rounds_total` | Failed | Passed | Fixed |
| `Stock.back_order` | Absent | Passed | Added |
| `Price.empty_cart` | Passed | Passed | Unchanged |
| `Stock.last_item` | Passed | Passed | Unchanged |

If the current run skips `rounds_total`, the tool reports `now_skipped`. If the test disappears from the report, the tool reports `missing`. Either way, it exits with code `1` so you can investigate before merging.

## Run the demo

You need Git and Python 3.11 or later. The demo uses synthetic data and runs without an AI assistant, a model account, or third-party Python packages. Use `python3` in place of `python` if your system requires it.

```sh
git clone https://github.com/and910805/agent-skills-tw.git
cd agent-skills-tw
python demo.py --lang en
```

[`demo.py`](demo.py) creates three small projects in a temporary directory and runs five tools. Switch to `--lang zh-TW` for Traditional Chinese or add `--json` to get the same results as structured data.

```text
Agent Skills TW   ·   Local demo with synthetic data
  Project directories   crate, front, service
  Affected crates       basket
  CLI tests             3 passed
  Test changes          1 fixed, 1 added
  Paired evaluation     baseline 2/4, candidate 3/4
```

To see which tests changed in the shopping cart example, run this command from the same directory.

```sh
python skills/test-delta/scripts/delta.py --lang en skills/test-delta/examples/before.xml skills/test-delta/examples/after.xml
```

## Install the skills

Switch to your own project directory and choose one installation method below. If you only need the command-line tools, run them directly from the repository you cloned for the demo.

### Codex

With Node.js and `npx` installed, you can start with `repo-preflight` and `pr-brief`.

```sh
npx skills add and910805/agent-skills-tw --agent codex --skill repo-preflight pr-brief
```

Try these prompts in Codex.

> Use `$repo-preflight` to find the test commands for the frontend and the API. Show me where to run each command and how you found it. Don't run the tests yet.

> Use `$pr-brief` to compare my branch with `main`. Exclude uncommitted changes. List the tests that passed separately from anything that still needs verification.

To choose other skills or a different assistant, run `npx skills add and910805/agent-skills-tw`.

### Claude Code

Add the marketplace in Claude Code, then install the skills you want. This example installs `test-delta` to compare test reports.

```text
/plugin marketplace add and910805/agent-skills-tw
/plugin install test-delta@agent-skills-tw
```

<details>
<summary>Install commands for the other seven skills</summary>

```text
/plugin install repo-preflight@agent-skills-tw
/plugin install cli-contract@agent-skills-tw
/plugin install pr-brief@agent-skills-tw
/plugin install eval-matrix@agent-skills-tw
/plugin install cargo-plan@agent-skills-tw
/plugin install rust-regression@agent-skills-tw
/plugin install rust-test-map@agent-skills-tw
```

</details>

### Manual installation

| Download v2.1.0 | Copy each extracted skill folder into |
|---|---|
| [Codex ZIP](https://github.com/and910805/agent-skills-tw/releases/download/v2.1.0/agent-skills-tw-codex-2.1.0.zip) | `.agents/skills/` in your project |
| [Claude Code ZIP](https://github.com/and910805/agent-skills-tw/releases/download/v2.1.0/agent-skills-tw-claude-code-2.1.0.zip) | `.claude/skills/` in your project |

You can verify the download against the [SHA-256 checksums](https://github.com/and910805/agent-skills-tw/releases/download/v2.1.0/SHA256SUMS.txt). Copy the entire folder for each skill you want. For example, a Codex installation of `test-delta` should include both `.agents/skills/test-delta/SKILL.md` and `.agents/skills/test-delta/scripts/`. If a folder already exists, review any local changes before merging.

## Browse the skills

Install each skill once. The assistant follows your language preference or matches your request. You can also ask it to draft a PR in English and explain the changes in Traditional Chinese. Select a skill name for its bilingual entry point or open the English guide directly.

| Skill | Example prompt | What it does |
|---|---|---|
| [`repo-preflight`](skills/repo-preflight/SKILL.md) · [Guide](skills/repo-preflight/GUIDE.en.md) | How do I test the frontend and the API? | Reads Node.js, Python, Rust, and Go project files to suggest commands and flag conflicting lockfiles. |
| [`cli-contract`](skills/cli-contract/SKILL.md) · [Guide](skills/cli-contract/GUIDE.en.md) | Does the CLI report the right error when an argument is missing? | Runs commands and checks exit codes, timeouts, JSON or NDJSON fields, and stderr. |
| [`test-delta`](skills/test-delta/SKILL.md) · [Guide](skills/test-delta/GUIDE.en.md) | Which tests went missing in this CI run? | Compares two JUnit XML reports and lists failures, fixes, skips, and missing tests separately. |
| [`pr-brief`](skills/pr-brief/SKILL.md) · [Guide](skills/pr-brief/GUIDE.en.md) | Draft a PR that excludes my uncommitted changes. | Lists the files in a Git diff so the assistant can draft a PR from the changes and verified test results. |
| [`eval-matrix`](skills/eval-matrix/SKILL.md) · [Guide](skills/eval-matrix/GUIDE.en.md) | The pass rate went up. Which tasks got worse? | Compares saved responses or scores by task and trial, then reports changes in pass rate, token usage, and cost. |
| [`cargo-plan`](skills/cargo-plan/SKILL.md) · [Guide](skills/cargo-plan/GUIDE.en.md) | I changed the parser. Which other crates should I test? | Reads Cargo manifests and follows local path dependencies to find affected packages. |
| [`rust-regression`](skills/rust-regression/SKILL.md) · [Guide](skills/rust-regression/GUIDE.en.md) | Does this test reproduce the bug before the fix? | Runs the same Cargo test in temporary copies of both versions and checks for the expected failure message. |
| [`rust-test-map`](skills/rust-test-map/SKILL.md) · [Guide](skills/rust-test-map/GUIDE.en.md) | How can I check that concurrent requests never exceed a shared quota? | Designs tests for boundaries, sequences of operations, and concurrency. Includes a [runnable Rust example](skills/rust-test-map/examples/quota.rs). |

> [!NOTE]
> `cli-contract` and `rust-regression` run code you supply. Use them only with commands and projects you trust. On Windows, a CLI timeout only guarantees termination of the direct child process. Replaying a Rust test requires Cargo, a valid `Cargo.lock`, and locally cached dependencies.

## Use in CI

All seven Python tools accept `--lang en` or `--lang zh-TW` immediately after the script name, before any subcommand. Both languages use the same JSON fields and exit codes. The Rust replay tool prints JSON by default. Add `--text` for a readable report. Some diagnostics from Python, Git, or the operating system may remain in English.

Run these commands from the root of this repository. Replace the sample files with your project data and use the exit code to decide whether the check passes.

<details>
<summary><strong>Compare JUnit reports</strong> · Catch missing tests before counting fixes</summary>

Check that both runs used the same platform, test filters, and shards. A renamed test can appear twice, once as missing under its old name and once as added under its new name.

| Exit code | Meaning |
|---|---|
| `0` | The check passed. By default, a test that failed in both runs does not block the check. |
| `1` | The comparison found a new failure, a missing test, or a newly skipped test. With `--strict`, persistent failures also block the check. |
| `2` | The reports could not be compared. For example, a report was empty or contained duplicate cases. |

```sh
python skills/test-delta/scripts/delta.py skills/test-delta/examples/before.xml skills/test-delta/examples/after.xml --strict --json
```

</details>

<details>
<summary><strong>Run a CLI test suite</strong> · Check successful commands and expected errors</summary>

```sh
python skills/cli-contract/scripts/contract.py --suite skills/cli-contract/examples/suite.json --json
```

The third case in the [sample suite](skills/cli-contract/examples/suite.json) passes when the command exits with code `2`, writes a JSON object with an `error` field to stderr, and leaves stdout empty.

</details>

<details>
<summary><strong>Compare two skill versions</strong> · Find failures hidden by the overall score</summary>

```sh
python skills/eval-matrix/scripts/matrix.py --lang en compare skills/eval-matrix/examples/en/plan.json skills/eval-matrix/examples/en/runs.json
```

The baseline passed 2 of 4 trials and the candidate passed 3. Both versions still failed trial 2 of `empty`, which appears under `both_failed`. The [saved responses](skills/eval-matrix/examples/en/responses.json) show that the candidate returned `null` when the task required an empty array (`[]`).

By default, every trial must have a score for both versions, and no passing trial may regress. Add `--min-pass-pct 90` and this example exits with code `1` because the candidate passed only 75% of trials.

</details>

## Development and testing

The Python tools use only the standard library. The full test suite also needs PyYAML for packaging checks.

```sh
python -m pip install "PyYAML>=6,<7"
python -m unittest discover -s tests -v
python demo.py --json
```

The suite skips Cargo integration tests if the Rust toolchain is unavailable. [GitHub Actions](https://github.com/and910805/agent-skills-tw/actions/workflows/check.yml) runs the suite on Ubuntu, Windows, and macOS. The Ubuntu job also compiles and runs the Rust example.

---

Maintained by [and910805](https://github.com/and910805) · [MIT license](LICENSE) · [Upgrade guide](UPGRADE.en.md) · [Report an issue](https://github.com/and910805/agent-skills-tw/issues)
