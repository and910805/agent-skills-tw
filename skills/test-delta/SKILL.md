---
name: test-delta
description: >
  比較兩份 JUnit XML，追查 CI 新增的失敗、漏跑、跳過、舊失敗與已修復案例。
  Compare JUnit XML reports across two revisions and explain test regressions or missing coverage.
---

# 測試差異

取得基準與目前兩份同範圍的 JUnit XML，先對齊作業名稱、平台、測試篩選和分片。若只拿到一份，可以說明該次結果，無法判定是哪次引入問題。

```sh
python "<skill-dir>/scripts/delta.py" before.xml after.xml --json
```

[delta.py](scripts/delta.py) 依測試套件路徑、類別和案例名稱配對。用[基準範例](examples/before.xml)和[修改後範例](examples/after.xml)可試出一項修復與一項新增。

- 先報 `new_failure`、`missing` 和 `now_skipped`。漏跑時先查改名、測試探索、矩陣及分片設定，確認原因再歸責。
- 將 `still_failing` 與 `fixed` 分列。從失敗變成跳過不能算修復。預設只擋本次新增的問題，使用 `--strict` 也會擋持續失敗。
- 結果 0 表示通過所選規則，1 表示有待處理的差異，2 表示輸入無法比較。空報告與同名重複案例都需要查證。
- 只讀取 UTF-8、每份不超過 32 MiB 的標準 JUnit 報告。以 testcase 直屬的 error、failure、skipped 為準。特殊重試欄位或改過名稱的案例需回查原報表。
- 輸出不含錯誤本文和系統日誌，名稱可能含參數資料，對外分享前先核對。

回覆附基準版本、目前版本、阻擋原因和最小重跑範圍。若比較條件不同，把限制寫在通過率之前。
