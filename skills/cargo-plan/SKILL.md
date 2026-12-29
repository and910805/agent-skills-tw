---
name: cargo-plan
description: "依 Rust 工作區的變更路徑或套件名稱安排 Cargo 測試、找出受影響的相依套件，並估算 target 目錄大小。Plan focused Cargo workspace checks, inspect downstream path dependencies and estimate local build output size offline."
---

# Cargo 影響範圍 · Cargo impact

[繁體中文指引](GUIDE.zh-TW.md) · [English guide](GUIDE.en.md)

從套件或變更路徑追蹤本機反向相依，先列出最接近的測試。只做規劃時保留現有建置產物。

Follow reverse path dependencies from a crate or changed file. Suggest the closest tests first and leave build outputs intact.

## 語言選擇 · Language

依使用者指定的語言回覆，未指定時沿用提問語言。中文請讀取 [繁體中文指引](GUIDE.zh-TW.md)，只需載入對應語言的指引。保留原始指令、路徑與 API 識別字。

Follow the user's language preference or match their request. For English, read the [English guide](GUIDE.en.md). Load just the selected guide. Keep commands, paths and API identifiers unchanged.

## 工具 · Tool

[`cargo_plan.py`](scripts/cargo_plan.py) · Python 3.11+

```sh
python scripts/cargo_plan.py --lang zh-TW --help
python scripts/cargo_plan.py --lang en --help
```
