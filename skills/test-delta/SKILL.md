---
name: test-delta
description: >
  比較兩份 JUnit XML，追查 CI 新增的失敗、漏跑、跳過、舊失敗與已修復案例。
  Compare JUnit XML reports across two revisions and explain test regressions or missing coverage.
---

# 測試差異 · Test changes

[繁體中文指引](GUIDE.zh-TW.md) · [English guide](GUIDE.en.md)

先對齊平台、篩選條件與分片，分開列出新增失敗、漏跑、跳過、持續失敗與修復。

Match platforms, filters and shards first. Separate new failures, missing cases, skips, persistent failures and fixes.

## 語言選擇 · Language

依使用者指定的語言回覆，未指定時沿用提問語言。中文請讀取 [繁體中文指引](GUIDE.zh-TW.md)，只需載入對應語言的指引。保留原始指令、路徑與 API 識別字。

Follow the user's language preference or match their request. For English, read the [English guide](GUIDE.en.md). Load just the selected guide. Keep commands, paths and API identifiers unchanged.

## 工具 · Tool

[`delta.py`](scripts/delta.py) · Python 3.11+

```sh
python scripts/delta.py --lang zh-TW --help
python scripts/delta.py --lang en --help
```
