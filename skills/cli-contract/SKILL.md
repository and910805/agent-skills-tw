---
name: cli-contract
description: >-
  驗證命令列工具在無互動環境中的退出碼、逾時、JSON 或 NDJSON 欄位與錯誤輸出。
  Use for offline CLI contract tests, including exit codes, timeouts, JSON or NDJSON fields, and stderr checks in CI.
---

# 命令列驗證 · CLI contracts

[繁體中文指引](GUIDE.zh-TW.md) · [English guide](GUIDE.en.md)

先確認命令可信再執行。按案例檢查退出碼、輸出格式、欄位和逾時。

Run only trusted commands. Verify exit codes, output formats, fields and time limits for each case.

## 語言選擇 · Language

依使用者指定的語言回覆，未指定時沿用提問語言。中文請讀取 [繁體中文指引](GUIDE.zh-TW.md)，只需載入對應語言的指引。保留原始指令、路徑與 API 識別字。

Follow the user's language preference or match their request. For English, read the [English guide](GUIDE.en.md). Load just the selected guide. Keep commands, paths and API identifiers unchanged.

## 工具 · Tool

[`contract.py`](scripts/contract.py) · Python 3.11+

```sh
python scripts/contract.py --lang zh-TW --help
python scripts/contract.py --lang en --help
```
