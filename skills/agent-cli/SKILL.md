---
name: agent-cli
description: >
  設計或實測給 AI 助理使用的命令列工具，排查非互動模式卡住、JSON 混入文字與錯誤退出碼。
  Design or test unattended CLIs for prompts, timeouts, JSON or NDJSON output and exit codes.
---

# 命令列檢測

依專案現有慣例與使用者語言工作。先列出助理會執行的代表性指令，按讀取、寫入、不可逆操作分組。新 CLI 先定義輸入輸出，現有 CLI 先重現使用者遇到的行為。

## 設計介面

| 情況 | 可驗證的行為 |
|---|---|
| 缺少必要輸入 | 沒有終端時立即非零退出，指出缺什麼、如何補上。互動模式可保留提示 |
| 機器讀取 | 沿用既有 JSON 選項，stdout 只輸出一份 JSON 或每行一筆 NDJSON，進度與警告走 stderr |
| 失敗與部分成功 | 用退出碼表達失敗，錯誤訊息區分輸入錯誤與執行錯誤，說明下一步 |
| 寫入與重試 | 預覽與正式操作共用驗證，預覽時不寫入。重跑同一請求要能辨識是否已完成 |
| 破壞性操作 | 要求明確同意，不能把 EOF 或空輸入當成確認 |
| 大量資料 | 清單提供合理上限、是否截斷以及下一頁方式 |

錯誤格式、驗證與相容性細節見 [介面設計範例](references/contract.md)。優先保留既有欄位、退出碼與文字模式。

## 實際檢測

[scripts/probe-cli.py](scripts/probe-cli.py) 會**真的執行命令**。先確認參數與副作用，報告會包含命令和輸出尾端，不要放入敏感值。寫入、刪除與預覽都應使用可拋棄資料。無法隔離的操作列為未測。

將 `<skill-dir>` 換成此技能目錄，`mycli` 換成實際命令。Windows 以原生執行檔或直譯器啟動。

```sh
python "<skill-dir>/scripts/probe-cli.py" -- mycli --help
python "<skill-dir>/scripts/probe-cli.py" --json -- mycli list --json
python "<skill-dir>/scripts/probe-cli.py" --expect fail --json -- mycli get missing-id --json
python "<skill-dir>/scripts/probe-cli.py" --timeout 5 --max-bytes 4096 -- mycli status
```

- 檢測器關閉標準輸入，預設 20 秒逾時。退出碼 0 代表未發現問題，1 代表有發現，2 代表檢測器輸入或啟動失敗。
- 檢查 `findings`、`exit_code` 和兩個輸出通道。成功的 JSON 指令看 stdout，預期失敗時兩個通道擇一可提供結構化錯誤。無效 UTF-8、未加引號的 `NaN` 或 `Infinity` 不算 JSON。
- `--max-bytes` 在收集輸出後判斷 stdout 是否過大。預設 30,000 位元組。避免對無限輸出使用。Windows 若無法附加 Job Object，逾時可能留下子程序。
- 提示文字與逾時只能當線索。核對程式規格，另以實際狀態差異確認預覽和重試。若要求修正，先保留失敗案例，再用相同參數重測。

回報指令、預期、實際結果和修正建議。將未測的操作與原因分開列出。
