---
name: eval-matrix
description: 離線配對比較兩版代理技能的通過率、退步案例、token 用量與費用。適用於規劃重複試驗或檢查改版結果。Use for paired offline evaluations of two agent skill versions, regression checks and cost gates.
---

# 配對評測 · Paired evaluation

[繁體中文指引](GUIDE.zh-TW.md) · [English guide](GUIDE.en.md)

依題目與試驗次數配對已保存的回覆或評分，分別回報缺漏、退步、用量與成本。工具不呼叫模型。

Pair saved responses or scores by task and trial. Report missing pairs, regressions, token use and costs. The tool runs offline.

## 語言選擇 · Language

依使用者指定的語言回覆，未指定時沿用提問語言。中文請讀取 [繁體中文指引](GUIDE.zh-TW.md)，只需載入對應語言的指引。保留原始指令、路徑與 API 識別字。

Follow the user's language preference or match their request. For English, read the [English guide](GUIDE.en.md). Load just the selected guide. Keep commands, paths and API identifiers unchanged.

## 工具 · Tool

[`matrix.py`](scripts/matrix.py) · Python 3.11+

```sh
python scripts/matrix.py --lang zh-TW --help
python scripts/matrix.py --lang en --help
```
