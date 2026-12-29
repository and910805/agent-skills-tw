# Verify a Rust fix with the same failing test

[繁體中文](GUIDE.zh-TW.md) · **English** · [Skill overview](SKILL.md)

Get trusted local copies of the source before and after the fix. Confirm that the package, features, platform, and toolchain match. Preserve the user's uncommitted changes. If only one version is available, provide a runnable test and the result for that version. Say which side of the comparison is still missing.

## Reduce the bug report to a test

1. Record the triggering input, required initial state, observed symptom, and outcomes the contract allows. Remove identifying details. Reproduce the incident first, then remove one unnecessary step at a time, checking for the same symptom after each change.
2. Prefer observations through the public API. Choose an assertion message specific to the bug. Avoid relying on a generic `panic`, a line number, or an entire stack trace. Verify that the test compiles against the old version.
3. Create a single file named `probe.rs` outside the project. This example assumes that `quota::Quota` must reject a request for zero units. Adapt it to the actual API.

```rust
#[test]
fn reject_empty() {
    let quota = quota::Quota::new(3);
    assert!(!quota.claim(0), "empty request accepted");
    assert_eq!(quota.left(), 3, "rejection changed balance");
}
```

## Replay the test in disposable copies

Run this command from the skill directory. Set `--member` to the same relative package directory in both workspaces. Omit it for a root package. Use the full test name for `--case`, including any module path. Set `--signature` to a distinctive substring of the expected failure message.

```sh
python scripts/replay.py --lang en --text ../before ../after --member crates/quota --probe ../probe.rs --case reject_empty --signature "empty request accepted" --repeat 2
```

You need Python 3.11 or later, Cargo, a local Rust toolchain, a usable `Cargo.lock`, and all dependencies cached locally. For each version in each round, the script makes a fresh source copy and build directory, installs the same test at `tests/local_regression_probe.rs`, and runs `cargo test --offline --locked` for that package, test target, and `--exact` name. It defaults to two rounds and removes each copy afterward. The `--text` report summarizes the rounds and verdict without the raw Cargo logs. Omit `--text` for JSON with stable status codes in both languages.

Run only trusted code. Build scripts and tests can still affect systems outside the temporary directory, for example by writing to absolute paths. If the test uses external services or could modify real data, use an isolated test environment. The script skips `.git`, `.hg`, `.svn`, `target`, and `.env`. It stops on links, special files, a conflicting test target, or disabled integration test discovery. Use the project's own isolation procedure if it depends on those items, external paths, a custom test harness, or specific feature flags.

| Verdict and exit code | What it means and what to do next |
| --- | --- |
| `regression-covered` (0) | In every round, the named test failed with the expected message before the fix and passed afterward. Keep the test and run the rest of the package's tests. |
| `not-reproduced` (1) | Both versions passed. Recheck the original input and preconditions. |
| `still-failing` (1) | Both versions failed with the expected message. Revisit the scope of the fix. |
| `new-failure` (1) | Only the newer version failed with the expected message. Inspect the changes that introduced the failure. |
| `unstable` (1) | The same version alternated between a pass and the expected failure. Control randomness, time, and execution order before retrying. |
| `inconclusive` or a tool error (2) | Zero tests, an ignored test, a compile error, a different failure message, or unrecognized output cannot establish the result. Inspect the raw Cargo output in a separate trusted copy. |

## Decide what to keep in the test suite

For a single boundary bug, keep a named counterexample and an adjacent valid value. If several incidents share one contract, use a table of cases to check that each rejection leaves the balance unchanged. If the bug requires a particular interleaving, control the order with synchronization points instead of relying on repeated runs.

Report both version identifiers, the test name, each round's results, the rule the permanent test should enforce, and any unverified conditions. A single passing case provides evidence only for that case.
