---
name: cli-contract
description: >-
  驗證命令列工具在無互動環境中的退出碼、逾時、JSON 或 NDJSON 欄位與錯誤輸出。
  Use for offline CLI contract tests, including exit codes, timeouts, JSON or NDJSON fields, and stderr checks in CI.
---

# 驗證命令列介面

先確認預期退出碼、成功時的 stdout 格式，以及失敗時的 stderr 格式。只執行已確認可信的程式與測試檔。子程序會沿用目前目錄、環境變數與使用者權限，仍可連網或寫入檔案。

## 執行

使用 Python 3.11 以上版本，只需標準函式庫。以下從本技能目錄執行，Linux 可改用 `python3`。

```sh
python scripts/contract.py --format json --key ok --stderr empty -- python -c "import json; print(json.dumps(dict(ok=True)))"
python scripts/contract.py --json --suite examples/suite.json
```

單次測試將程式及各引數放在 `--` 後。多案例測試可複製 [範例](examples/suite.json)，保留 `cases` 陣列。各案例的 `argv` 是字串陣列，首項若為 `{python}` 就使用執行檢查器的同一個 Python。整份檔案通過驗證後才依序執行。上限為 1 MiB、100 個案例。

| 單次選項 | 案例欄位 | 用途 |
| --- | --- | --- |
| `--exit-code` | `exit_code` | 預期退出碼，預設 0 |
| `--timeout` | `timeout` | 每例秒數，預設 5，須大於 0 且不超過 300 |
| `--max-bytes` | `max_bytes` | stdout 與 stderr 各自的位元組上限，預設 1 MiB，最多 8 MiB |
| `--format` | `format` | stdout 可選 `any`（預設）、`empty`、`json`、`ndjson` |
| `--key` | `keys` | 可重複指定的頂層欄位，案例使用字串陣列。只檢查欄位存在 |
| `--stderr` | `stderr` | 可選 `any`（預設）、`empty`、`nonempty`。空白也算輸出 |
| `--error-key` | `error_key` | 要求 stderr 是含指定頂層欄位的 JSON 物件 |

JSON 必須是 UTF-8，拒絕重複欄名、NaN 與 Infinity。NDJSON 至少一行，每行一個物件，逐行檢查所有指定欄位，不接受空白行。

## 判讀結果

退出碼 `0` 表示全部通過，`1` 表示檢查失敗或程式無法啟動，`2` 表示選項或測試檔有誤。加上 `--json` 取得含 `ok`、`cases` 的報告。依案例、行號與欄位編號（由 1 起算）定位失敗。報告省略命令、引數和輸出內容，避免將憑證放入系統可見的命令列。

stdin 會立即回傳 EOF，stdout 與 stderr 接到管線，無互動終端機。逾時或超量時，POSIX 會終止子程序所在的程序群組，Windows 只終止直接子程序。避免測試會另啟背景常駐程序的命令。
