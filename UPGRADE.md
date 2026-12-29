**繁體中文** · [English](UPGRADE.en.md) · [回到首頁](README.md)

# 從 1.x 升級

2.0 沿用 `and910805/agent-skills-tw` 的安裝位置，重新設計了五個技能和它們的工具介面。先用小型範例核對行為，再替換既有 CI 指令。保留你自行修改的技能檔案，避免在安裝時覆蓋。

| 舊版 | 新版 | 遷移時要注意 |
|---|---|---|
| repo-preflight | [repo-preflight](skills/repo-preflight/SKILL.md) | 單一目錄維持 `checks`，新增 `--depth` 時改讀 `projects` |
| pr-brief | [pr-brief](skills/pr-brief/SKILL.md) | 可用 `brief.py --base main --json` 產生路徑清單 |
| agent-cli | [cli-contract](skills/cli-contract/SKILL.md) | 用 `--format json` 驗證內容，`--json` 控制報告格式。將模糊的預期失敗改寫成確切的 `--exit-code`。新版不輸出命令或輸出尾端，也不自動推測提示文字 |
| skill-eval | [eval-matrix](skills/eval-matrix/SKILL.md) | 模型執行交給既有工作流程，匯入保存的回覆或評分。每次對照兩版。若有三組，固定一組基準後分別比較。舊版工作目錄格式無法直接匯入 |
| rust-dev | [cargo-plan](skills/cargo-plan/SKILL.md) | 靜態分析受影響套件，`--footprint` 可查用量，工具不再刪除快取 |
| rust-guardrails | [rust-regression](skills/rust-regression/SKILL.md) | 準備修正前後兩份專案，以相同整合測試對照結果。沒有反轉提交的步驟 |
| rust-verify | [rust-test-map](skills/rust-test-map/SKILL.md) | 從性質、輸入邊界與狀態序列設計案例，可直接執行附帶的 [Rust 範例](skills/rust-test-map/examples/quota.rs) |
| 新增 | [test-delta](skills/test-delta/SKILL.md) | 直接比較兩份 JUnit XML，注意測試改名會呈現一筆漏跑和一筆新增 |

新舊名稱不同的技能可能同時出現在助理選單。確認新的指令和測試後，再透過原本的安裝工具停用不用的版本。

需要核對舊介面或來源時，請參閱 [1.0.0 版本](https://github.com/and910805/agent-skills-tw/tree/v1.0.0)、[當時的授權](https://github.com/and910805/agent-skills-tw/blob/v1.0.0/LICENSE)及[來源清單](https://github.com/and910805/agent-skills-tw/blob/v1.0.0/CREDITS.md)。
