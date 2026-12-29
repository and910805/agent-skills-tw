---
name: pr-brief
description: >
  根據 Git 分支差異、暫存區或指定提交，撰寫可審查的 PR 標題和說明，區分已驗證與未驗證項目。
  Draft a pull request description from a Git diff and actual test evidence.
---

# PR 變更摘要

先選對比較範圍，再寫給審查者。沿用儲存庫的 PR 範本與使用者指定的語言。

## 選擇範圍

先看 `git status --short --branch` 與本機可用的分支。優先採用使用者指定的基準，否則查 `git symbolic-ref --short refs/remotes/origin/HEAD` 及專案指引。若無法判斷且不同基準會改變內容，先釐清。

| 請求 | 比較方式 |
|---|---|
| 整個 PR | 用 `git merge-base <base> HEAD` 確認共同祖先。用 `git diff <base>...HEAD` 看此次分支引入的變更，用 `git log --oneline <base>..HEAD` 補充動機 |
| 已暫存的修改 | `git diff --cached` |
| 所有未提交的修改 | `git diff HEAD`，另依 `git ls-files --others --exclude-standard` 辨認未追蹤檔案，逐一確認相關性 |
| 一筆指定提交 | `git show <sha>`。合併提交要先選定對照的父提交 |

若找不到共同祖先或缺少參照，說明限制。比較前不需切換分支。整個 PR 的草稿要排除未提交的變更，即使它們看起來與 PR 有關。

## 先產出範圍清單

用 [brief.py](scripts/brief.py) 產生本機清單。以下三種模式擇一。從子目錄執行時也會涵蓋整個儲存庫。

```sh
python "<skill-dir>/scripts/brief.py" --repo . --base main --json
python "<skill-dir>/scripts/brief.py" --repo . --staged
python "<skill-dir>/scripts/brief.py" --repo . --working
```

分支模式會記下共同祖先與 HEAD 的 SHA。文字版預設最多列出 40 個路徑，JSON 版包含所有路徑與改名紀錄。工作目錄模式以 `?` 標示未追蹤檔。這是依路徑初分的清單，沒有檔案內容或測試結論。若出現歧義、尚未解決的合併衝突或沒有差異，先回報現況。

## 找出審查者需要的資訊

- 先看相同比較範圍的 `--stat` 與 `--name-status`，再分組讀取相關程式、設定及測試。用實際改動確認提交訊息裡的主張。
- 說明哪個使用情境改變、如何重現，以及先前與現在的行為。若有相容性或資料遷移成本，指出受影響的呼叫端與處理方式。大批產生檔可以按來源分組。
- 只有目前範圍確實執行過的檢查，或能對應到該版提交的 CI，才寫入通過項目。工作目錄有額外變更時，注明測試實際涵蓋哪個版本。新增測試檔本身無法證明已通過。
- 不要把原始日誌、私有路徑或憑證放進說明。只引用有依據的 issue 編號。

交付一個描述效果的標題、一段動機與行為變化、驗證結果，以及必要的審查重點。沒有差異時直接回報比較範圍和結果。撰寫草稿不需要提交、推送或開 PR。
