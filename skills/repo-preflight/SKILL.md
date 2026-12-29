---
name: repo-preflight
description: >
  找出陌生專案的測試、型別及格式檢查指令，或為指定子專案規劃最小驗證流程。
  Discover local check commands for Node.js, Python, Rust and Go when onboarding or planning verification.
---

# 專案健檢

依使用者語言回覆。先確認要檢查的目錄與變更範圍。根目錄有多個套件時，分別檢查根目錄及受影響的套件。

1. 讀取適用的專案指引與 CI 工作流程。以專案指定的工作目錄、工具版本、環境與指令為準。
2. 用 Python 3.11 以上執行 [preflight.py](scripts/preflight.py)。它只讀指定目錄，不會遞迴、安裝套件或執行專案指令。

   ```sh
   python "<skill-dir>/scripts/preflight.py" . --json
   ```

3. `checks` 列出候選指令與依據。核對原始設定，尤其是 Node 的前後置腳本、環境變數與測試目標。若 `warnings` 提到多份鎖檔，從 CI 找出實際使用的工具。沒有候選指令時，讀取 README、Makefile 或 CI，保留無法確認的項目。
4. 只要求計畫時，在此停下。要求實際驗證時，先檢查副作用，再按變更範圍執行必要指令。單一 Rust crate 優先用 `-p` 限縮範圍。確認測試確實有跑到目標案例，記錄略過和環境限制。

交付時列出工作目錄、指令、依據與狀態。將「尚未執行」、「執行失敗」、「已通過」分開。偵測工具順利完成只代表計畫已建立。
