---
name: repo-preflight
description: >
  找出陌生專案的測試、型別及格式檢查指令，或在多套件儲存庫中定位受影響的子專案。
  Discover local check commands for Node.js, Python, Rust and Go when onboarding or planning verification.
---

# 專案健檢 · Project preflight

[繁體中文指引](GUIDE.zh-TW.md) · [English guide](GUIDE.en.md)

只讀取專案設定，列出檢查指令與適用目錄。辨認鎖檔衝突，將建議和實際執行結果分開。

Inspect project settings without running code. List checks by working directory, flag conflicting lockfiles and distinguish suggestions from actual results.

## 語言選擇 · Language

依使用者指定的語言回覆，未指定時沿用提問語言。中文請讀取 [繁體中文指引](GUIDE.zh-TW.md)，只需載入對應語言的指引。保留原始指令、路徑與 API 識別字。

Follow the user's language preference or match their request. For English, read the [English guide](GUIDE.en.md). Load just the selected guide. Keep commands, paths and API identifiers unchanged.

## 工具 · Tool

[`preflight.py`](scripts/preflight.py) · Python 3.11+

```sh
python scripts/preflight.py --lang zh-TW --help
python scripts/preflight.py --lang en --help
```
