# Design Rust tests from an API contract

[繁體中文](GUIDE.zh-TW.md) · **English** · [Skill overview](SKILL.md)

Read the public types, documentation, call sites, and existing tests. Describe the observable state before and after each operation, the errors the contract permits, and the outcomes it forbids. If the specification and implementation disagree, flag the discrepancy for clarification. Avoid assuming the current behavior is correct.

## Choose checks that expose specific bugs

Consider a quota API that grants a request in full or rejects it. The requested amount must be positive and cannot exceed the remaining balance. A rejection must leave the balance unchanged. For each case, identify a bug that would make the test fail.

| Risk | Input or schedule | Expected observation | Bug this catches |
| --- | --- | --- | --- |
| Wrong comparison operator | Start with 4 units for each request of 0, 3, 4, or 5 | Reject, grant, grant, reject. The respective balances are 4, 1, 0, and 4. | Rejecting a request that exactly exhausts the balance |
| Arithmetic at the limit | Set both capacity and request to `usize::MAX` | The request succeeds and leaves 0 units. | Overflow in an intermediate calculation |
| Deduction on rejection | Try capacities 0 through 5 and every four-step sequence of requests from 0 through 4 | At each step, the decision agrees with an independent ledger and spent units plus the balance equal the initial capacity. | A previous rejection changes the next result. |
| Concurrent requests | Start 8 threads that each request 1 unit from a shared quota of 3 | After all threads finish, exactly 3 requests have succeeded and the balance is 0. | Separate reads and writes allow too many requests to succeed. |

## Turn the plan into tests

1. **Boundaries.** For each boundary, test the nearest representable value on either side and the boundary itself. Reset the initial state for each row. Check both the return value and side effects. For string lengths, first specify the unit, such as bytes or Unicode scalar values.
2. **Properties.** Choose a model independent of the implementation. The example tracks cumulative spending to check code that subtracts from a balance. Compare after every step so a correct final balance cannot hide an earlier error. Here the input range is small enough to enumerate all 3,750 histories. For larger inputs, record the seed, generator version, and smallest failing sequence. Minimize it by removing operations first, then shrinking their arguments.
3. **Concurrency.** Check which operations the API allows to overlap. Start workers together with a `Barrier`. Launch every worker before calling `join` on each one. Check for panics, count successes, and inspect the final state. Leave the identities of the winning threads unspecified. If the contract depends on a particular order, enforce it with channels or synchronization points in the test.

## Run the standalone example

[examples/quota.rs](examples/quota.rs) uses only the Rust standard library. Run these commands from the skill directory in a shell with `mktemp`. The compiled test binary goes into a new temporary directory.

```sh
out="$(mktemp -d)" &&
rustc --edition=2021 --test examples/quota.rs -o "$out/quota-tests" &&
  "$out/quota-tests"
```

To run only the concurrency test, append `--exact tests::eight_workers_compete_for_three_units` to the test binary invocation. A simultaneous start cannot exercise every possible interleaving. The example uses a single atomic counter. It checks neither fairness nor whether writes to other fields become visible to other threads.

Order the test plan by risk. For each row, include the proposed test location, input, expected observation, bug it could expose, and command to run it. Distinguish cases already run, cases still to write, and schedules that remain unverified.
