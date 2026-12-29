# Credits

`rust-dev` draws on these skills and references:

- [Jeffallan/claude-skills: `rust-engineer`](https://github.com/Jeffallan/claude-skills) (MIT) — core workflow and MUST / MUST NOT rules
- [actionbook/rust-skills](https://github.com/actionbook/rust-skills): the "ask why before fixing" approach and performance priorities
- [apollographql/skills: `rust-best-practices`](https://github.com/apollographql/skills/tree/main/skills/rust-best-practices) (MIT) — linked for detailed rules
- [Cargo Book: Optimizing Build Performance](https://doc.rust-lang.org/cargo/guide/build-performance.html) and the [Rust Performance Book](https://nnethercote.github.io/perf-book/compile-times.html)

`rust-guardrails` adapts the approach of [`correct`](https://github.com/cursor/plugins/blob/main/pstack/skills/correct/SKILL.md) from Lauren Tan's pstack (MIT) to Rust.

`agent-cli` draws on:

- [awesome-headless-agents](https://github.com/jackypan1989/awesome-headless-agents) — the headless test
- [The Complete Guide to pstack, part 1](https://www.techtwitter.com/articles/the-complete-guide-to-pstack-pt-1-2094457600259842065) by Lauren Tan: subcommands, `--dry-run`, and errors that tell the agent what to do instead
- [cursor/plugins: `cli-for-agents`](https://github.com/cursor/plugins/tree/main/cli-for-agent) (MIT) — design checklist
- [Rewrite Your CLI for AI Agents](https://justin.poehnelt.com/posts/rewrite-your-cli-for-ai-agents/) by Justin Poehnelt: input validation and output limits

`skill-eval` draws on [Lauren Tan's pstack](https://github.com/cursor/plugins/tree/main/pstack) (MIT) — the [`no-prose`](https://github.com/cursor/plugins/blob/main/pstack/skills/no-prose/SKILL.md) skill and its eval playbook

`rust-verify` adapts the approach of [`create-formal-verification-skill`](https://github.com/cursor/plugins/blob/main/pstack/skills/create-formal-verification-skill/SKILL.md) from Lauren Tan's pstack (MIT) to Rust. The tool limits come from the [Miri](https://github.com/rust-lang/miri), [loom](https://docs.rs/loom), [Kani](https://model-checking.github.io/kani/), and [proptest](https://proptest-rs.github.io/proptest/) docs.
