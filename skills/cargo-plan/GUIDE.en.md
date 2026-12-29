# Choose which Cargo tests to run after a change

[繁體中文](GUIDE.zh-TW.md) · **English** · [Skill overview](SKILL.md)

Identify the package, change, or build directory the user wants to investigate. Find the outermost `Cargo.toml` that declares a `[workspace]`. For a standalone package, use its own directory. Run these commands from the skill directory, replacing `../repo` with the project root.

```sh
python scripts/cargo_plan.py --lang en ../repo --changed crates/parser/src/token.rs
python scripts/cargo_plan.py --lang en ../repo -p parser -p formatter --json
python scripts/cargo_plan.py --lang en ../repo --footprint
```

The script requires Python 3.11 or later. It only reads files and works without Rust installed. Repeat `--changed` for multiple paths relative to the workspace root, including deleted files. To select packages by `package.name`, use `-p` once per package. Choose one selection method or omit both to list every package the script finds.

## Decide how far to test

1. Read `warnings` first. Changes to the root `Cargo.lock`, `Cargo.toml`, or Rust toolchain files, paths under `.cargo`, and changes with no identifiable owner select all packages. For shared generators or data files, check `build.rs`, `include!`, and the project's CI configuration. Add any packages that read those files.
2. Start with packages at `distance` 0. Packages at distance 1 depend directly on them. Each later group is one step farther away along the shortest dependency path. Use `path_dependencies` to explain why a package needs testing. For internal changes, give the narrowest command first. For changes to public types, macros, or build outputs, also list the follow-up checks in order.
3. Treat `integration_tests` as candidate targets. Check the test names, required features, and platform constraints. For example, if only UTF-8 decoding changed and the `parser` package has `tests/decode.rs`, run these commands in order from the workspace root.

```sh
cargo test --locked --offline -p parser --test decode -- --list
cargo test --locked --offline -p parser --test decode -- utf8::reject_truncated --exact
cargo test --locked --offline -p parser
```

If the user asks only for a plan, stop after providing the commands. Cargo compiles and runs project code. Before running it, confirm that the project is trusted, the lockfile is usable, and the dependencies are cached locally. If the named test doesn't run, check the test list again. Zero tests provide no evidence of a pass.

## Interpret the size estimate and its limits

`--footprint` sums the lengths of regular files under the workspace's `target/`, grouped by the first two directory levels. Report the largest groups, their byte counts, and the number of unreadable entries. Check `CARGO_TARGET_DIR`, Cargo configuration, and shared caches. The scan skips symbolic links and junctions and may count hard links more than once. File lengths can differ from disk usage. Leave existing caches intact.

The script follows local `path` dependencies, including inherited, renamed, optional, build, development, and platform-specific dependencies. It cannot resolve active features, `[patch]` overrides, external sources, or custom workspace layouts. If the plan is uncertain, cross-check it with `cargo metadata --format-version 1 --locked --offline` in a trusted environment with all dependencies cached. Report suggested commands, actual results, and untested scenarios separately.
