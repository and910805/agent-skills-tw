---
name: pr-brief
description: >
  根據 Git 分支差異、暫存區或指定提交，撰寫可審查的 PR 標題和說明，區分已驗證與未驗證項目。
  Draft a pull request description from a Git diff and actual test evidence.
---

# PR 摘要 · PR brief

[繁體中文指引](GUIDE.zh-TW.md) · [English guide](GUIDE.en.md)

選好 Git 比較範圍，查閱變更與測試證據。撰寫草稿時標示未驗證項目。

Choose the Git scope, inspect the changes and test evidence, then draft the PR with unverified items clearly marked.

## 語言選擇 · Language

依使用者指定的語言回覆，未指定時沿用提問語言。中文請讀取 [繁體中文指引](GUIDE.zh-TW.md)，只需載入對應語言的指引。保留原始指令、路徑與 API 識別字。

Follow the user's language preference or match their request. For English, read the [English guide](GUIDE.en.md). Load just the selected guide. Keep commands, paths and API identifiers unchanged.

## 工具 · Tool

[`brief.py`](scripts/brief.py) · Python 3.11+

```sh
python scripts/brief.py --lang zh-TW --help
python scripts/brief.py --lang en --help
```
