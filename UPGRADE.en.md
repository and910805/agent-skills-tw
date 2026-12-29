[繁體中文](UPGRADE.md) · **English** · [Back to the README](README.en.md)

# Upgrading from 1.x

The installation source is still `and910805/agent-skills-tw`. Five skills have new names and command-line interfaces in 2.0. Save any local customizations before installing, then try the bundled examples before changing your CI jobs.

| 1.x | 2.0 | What to change |
|---|---|---|
| `repo-preflight` | [repo-preflight](skills/repo-preflight/SKILL.md) | A single project still returns `checks`. When you pass `--depth`, read each project's checks from the `projects` array. |
| `pr-brief` | [pr-brief](skills/pr-brief/SKILL.md) | Use `brief.py --base main --json` to list the files changed on your branch since it diverged from `main`. |
| `agent-cli` | [cli-contract](skills/cli-contract/SKILL.md) | Use `--format json` to validate the command's output and `--json` to request a machine-readable report. Specify the exact expected `--exit-code`. Reports omit command arguments and output excerpts. The tool no longer guesses whether the command prompted for input. |
| `skill-eval` | [eval-matrix](skills/eval-matrix/SKILL.md) | Run the model in your own workflow, then import saved responses or scores. Compare two versions at a time. For three versions, compare each candidate against the same baseline. Convert old workspace data to the new record format first. |
| `rust-dev` | [cargo-plan](skills/cargo-plan/SKILL.md) | Identify affected crates from local manifests. Use `--footprint` to measure build output. The tool leaves caches untouched. |
| `rust-guardrails` | [rust-regression](skills/rust-regression/SKILL.md) | Provide separate source trees from before and after the fix. The tool runs the same integration test on disposable copies without reverting a commit. |
| `rust-verify` | [rust-test-map](skills/rust-test-map/SKILL.md) | Design tests around properties, boundary values and sequences of operations. Try the standalone [Rust example](skills/rust-test-map/examples/quota.rs). |
| New in 2.0 | [test-delta](skills/test-delta/SKILL.md) | Compare two JUnit XML reports. A renamed test can show up as one missing case and one new case. |

Renamed skills can appear alongside their predecessors in your agent's menu. Once the new commands and tests work, disable any old versions you no longer need using the tool that installed them.

For earlier behavior and attribution, see the [1.0.0 source](https://github.com/and910805/agent-skills-tw/tree/v1.0.0), [license](https://github.com/and910805/agent-skills-tw/blob/v1.0.0/LICENSE) and [credits](https://github.com/and910805/agent-skills-tw/blob/v1.0.0/CREDITS.md).
