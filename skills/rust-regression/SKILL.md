---
name: rust-regression
description: "從真實 Rust 缺陷縮出最小回歸測試，在修正前後的暫存副本核對同一個失敗訊號，再決定保留哪條規則。Replay a reported Rust bug in disposable copies, verify exact test evidence and choose a regression guard."
---

# Rust 回歸驗證 · Rust replay

[繁體中文指引](GUIDE.zh-TW.md) · [English guide](GUIDE.en.md)

只對可信任的兩份程式碼執行。確認舊版因指定錯誤而失敗，新版相同測試通過。零項測試不算通過。

Use trusted source trees. Confirm the exact test fails for the expected reason before the fix and passes afterward. Zero tests are inconclusive.

## 語言選擇 · Language

依使用者指定的語言回覆，未指定時沿用提問語言。中文請讀取 [繁體中文指引](GUIDE.zh-TW.md)，只需載入對應語言的指引。保留原始指令、路徑與 API 識別字。

Follow the user's language preference or match their request. For English, read the [English guide](GUIDE.en.md). Load just the selected guide. Keep commands, paths and API identifiers unchanged.

## 工具 · Tool

[`replay.py`](scripts/replay.py) · Python 3.11+

```sh
python scripts/replay.py --lang zh-TW --help
python scripts/replay.py --lang en --help
```
