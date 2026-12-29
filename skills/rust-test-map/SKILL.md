---
name: rust-test-map
description: "把 Rust API 契約轉成可執行的邊界、性質與並行測試計畫，挑選獨立判準和可重現的反例。Design Rust boundary, property and concurrency tests with explicit oracles, reproducible inputs and a standalone example."
---

# Rust 測試設計 · Rust test design

[繁體中文指引](GUIDE.zh-TW.md) · [English guide](GUIDE.en.md)

從 API 契約推導可觀察的測試判準，涵蓋極值、操作序列與執行緒交錯。區分計畫與已跑過的測試。

Derive observable checks from the API contract. Cover limits, operation sequences and thread schedules. Separate the plan from executed tests.

## 語言選擇 · Language

依使用者指定的語言回覆，未指定時沿用提問語言。中文請讀取 [繁體中文指引](GUIDE.zh-TW.md)，只需載入對應語言的指引。保留原始指令、路徑與 API 識別字。

Follow the user's language preference or match their request. For English, read the [English guide](GUIDE.en.md). Load just the selected guide. Keep commands, paths and API identifiers unchanged.

[可執行的 Rust 範例 · Runnable Rust example](examples/quota.rs)
