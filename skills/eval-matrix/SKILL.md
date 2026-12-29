---
name: eval-matrix
description: 離線配對比較兩版代理技能的通過率、退步案例、token 用量與費用。適用於規劃重複試驗或檢查改版結果。Use for paired offline evaluations of two agent skill versions, regression checks and cost gates.
---

# 配對評估兩版技能

用 Python 3.11 以上的標準函式庫執行下列指令。路徑以本技能目錄為準。腳本在本機建立、評分及分析紀錄，不呼叫模型。

## 先看合成範例

```sh
python scripts/matrix.py compare examples/plan.json examples/runs.json
python scripts/matrix.py compare examples/plan.json examples/runs.json --min-pass-pct 90 --json
```

第一行會列出四組配對，通過率由 50% 升至 75%，但 `empty` 第 2 次兩版都失敗。第二行示範未達 90% 門檻，預期結束碼為 1。

## 建立自己的試驗

1. 複製 [plan.json](examples/plan.json) 為工作目錄的 `plan.json`。用 `baseline`、`candidate` 標示兩個不同的固定版本，`trials` 填每題重複次數。以 `tasks` 的唯一鍵識別題目，值記錄輸入和可驗證的通過條件。先決定門檻，保留代表性案例及過去失敗的案例。
2. 執行 `python scripts/matrix.py prepare plan.json --out runs.json`。每題每次各有兩筆紀錄，版本順序交替。只建立新檔。變更計畫後要另建紀錄，程式會核對計畫摘要。
3. 用相同模型、工具權限與輸入，在獨立環境執行每筆試驗。只把題目交給受測代理，評分時再用通過條件。可用現有執行紀錄回填，保留原始輸出供複核。
4. 依 [runs.json](examples/runs.json) 回填。每個 `task`、`trial`、`version` 組合只能出現一次。`passed` 填 `true` 或 `false`，尚未評分保留 `null`。實際失敗要記錄，避免只保留成功結果。`tokens` 填輸入及輸出的合計，`cost_usd_micros` 以百萬分之一美元為單位，兩者均填非負整數，未知保留 `null`。

## 用標準答案批改已儲存的回覆（選用）

```sh
python scripts/matrix.py grade examples/plan.json examples/responses.json --out graded.json --json
python scripts/matrix.py compare examples/plan.json graded.json
```

依 [responses.json](examples/responses.json) 製作輸入檔。在 `prepare` 產生的紀錄副本加入 `expected`，每題指定一種比對方式，並把每筆 `passed` 欄位換成 `response` 字串。未收到回覆時填 `null`，留待 `compare` 列出缺漏。

- `{"exact":"栗子、香蕉"}` 要求文字逐字相同，包含空白和換行。
- `{"json":[]}` 會把整段回覆解析為 JSON，再比對值。忽略物件鍵的順序，保留陣列順序，布林值與數字分開判斷。格式錯誤或重複鍵算失敗。

`grade` 只比對資料，不執行回覆內容。結果寫入新檔，保留用量與費用，省略原文及答案。批改完成即回傳 0，再用 `compare` 檢查門檻。

## 判讀差異與門檻

```sh
python scripts/matrix.py compare plan.json runs.json --max-regressions 0 --min-pass-pct 80 --max-extra-tokens 500 --max-extra-cost-usd-micros 10000 --json
```

- 每組配對等權。只計入兩版都有評分的同題同次結果。逐一檢查 `missing` 缺漏、`regressions` 由成功轉失敗、`gains` 由失敗轉成功、`both_failed` 兩版皆失敗。
- 差值為新版減基準版，通過率差以百分點表示。費用和 token 各自只加總雙方都有該數值的配對，報告時附上各自的配對數。若設定用量或費用增量上限，該項資料須齊全。
- 預設要求配對完整且零退步，沒有最低通過率或用量上限。上述數值只供示範。回報未達標原因和具體題號，小樣本結果僅描述這批試驗。
- 結束碼 `0` 表示成功，`1` 表示有缺漏或未達門檻，`2` 表示參數、資料或檔案錯誤。移除 `--json` 即可直接閱讀報告。
