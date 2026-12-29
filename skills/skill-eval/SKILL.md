---
name: skill-eval
description: >
  比較完整、精簡與未裝技能的任務結果，評估 SKILL.md 精簡後的品質與成本。
  Benchmark or trim existing agent skills with controlled tasks, automated checks and blinded reviews.
---

# 技能評測

先決定要回答的問題，例如「刪掉建置指引後，助理是否會多跑整個工作區的測試」。先讀內容，能用既有測試確認的錯誤或重複先標出。不要因為一般案例沒有觸發，就刪掉避免資料遺失等低頻但重要的限制。

## 設計一輪比較

- 保留完整版本 `full`，建立只移除待測段落的 `trimmed`，再加上不安裝技能的 `none`。各組使用同一模型、任務、初始檔案與資源限制。
- 選少量真實任務。提示與資料夾名稱避免洩漏評測目的。事先訂下保留、刪除與判定無效的條件，先跑小規模試驗確認任務能區分各組。
- 檢查程式在完成任務的目錄內執行。每行輸出 `PASS 名稱` 或 `FAIL 名稱`，正常評分結束時退出 0。每輪單次執行的名稱去除首尾空白後必須非空且唯一。非零退出、逾時、零項或重複名稱都會中止評分。用正反例驗證檢查器本身。
- 可從環境變數讀取檔案。用 `RUN_DIFF` 看變更、`RUN_ANSWER` 看最後回答、`RUN_COMMANDS` 看記錄中的 Bash 指令。沒有執行紀錄時 `RUN_COMMANDS` 為空字串，無法驗證操作過程。

以下為設定範例。路徑相對於 `config.json`，各技能目錄都要含有 `SKILL.md`。使用自己的任務、程式與預算。

```json
{
  "skill": "rust-dev",
  "arms": {"full": "arms/full", "trimmed": "arms/trimmed", "none": null},
  "tasks": [
    {"id": "ledger", "prompt": "請修好 ledger 的編譯錯誤。",
     "fixture": "ledger", "check": "check_ledger.py"}
  ],
  "runs": 3,
  "max_usd_per_run": 1,
  "rule": "若 none 全部通過，本輪無法判斷。若 full 在任一必要檢查比 trimmed 多通過至少兩次，保留該段。"
}
```

## 執行與評分

將 `<skill-dir>` 換成此技能目錄。需要 Git 與 Python。讓輸出目錄獨立於受測專案，使用全新的路徑。只使用可信任的任務和檢查程式。

```sh
python "<skill-dir>/scripts/skill_eval.py" prep config.json out
```

`prep` 只建立暫存工作區並列出次數與預算。以下 `run` 會以已登入的 Claude CLI 執行任務，**會使用模型額度並允許執行命令**。確認已有授權與預算再執行。重試缺少紀錄的任務可能額外計費。陌生專案先用隔離環境。

```sh
python "<skill-dir>/scripts/skill_eval.py" run out --jobs 2
python "<skill-dir>/scripts/skill_eval.py" grade out --timeout 120
python "<skill-dir>/scripts/skill_eval.py" report out
```

- 離線模式可跳過 `run`，由獨立工作者在 `out/key.json` 所列的工作區完成相同任務，再執行 `grade out --no-transcripts` 和 `report out`。直接指明技能路徑時，只能測內容效果，無法驗證自動觸發。空白工作區的結果只能用於測試評分流程。
- `.py` 檢查由目前的 Python 執行。其他檢查需能直接執行。每支檢查預設 120 秒。錯誤可查 `out/runs/<id>/check.log`。重新評分會先移除本次選取的舊分數與盲評檔。
- 需要人工判斷時，先確認 `out/packets/` 沒有洩漏組別，再連同明確準則交給獨立評審。保留 `key.json`，只讓評審回傳 `{"<id>":{"清楚度":4}}` 這類評分，寫入 `out/scores.json` 後再執行報表。

## 解讀結果

先看報表的 Problems 和實際差異。對照組讀到技能時排除該次，已安裝但沒開啟時先檢查觸發條件。若正確解答被誤判，修好檢查器再重評所有組別。小樣本相差一次時保留不確定性。依事先訂下的規則提出建議，附每組通過數、樣本數、可得的成本與 token、修改前後位元組數、未驗證的情境。
