# Agent Skills TW

[![Check](https://github.com/and910805/agent-skills-tw/actions/workflows/check.yml/badge.svg)](https://github.com/and910805/agent-skills-tw/actions/workflows/check.yml)
[![MIT](https://img.shields.io/badge/license-MIT-2b7453)](LICENSE)

給 Codex、Claude Code 和支援 Agent Skills 的開發助理使用的 **7 個繁體中文技能**。從接手專案、實測 CLI 到撰寫 PR，讓每個結論都能對回指令、程式差異或測試結果。

## 快速開始

在想使用技能的專案中，用 [skills CLI](https://github.com/vercel-labs/skills) 選擇技能與助理。

```sh
npx skills add and910805/agent-skills-tw
```

只想先試一個技能，可以用以下指令。

```sh
npx skills add and910805/agent-skills-tw --skill repo-preflight
```

在 Codex 中試試看這兩個請求。

> 用 `$repo-preflight` 找出這個專案怎麼跑測試。列出指令和依據，先不要執行。

> 用 `$pr-brief` 比較目前分支與 main，寫一份繁中 PR 草稿。把已通過和還沒跑的檢查分開。

## 技能目錄

| 技能 | 適用時機 | 會得到什麼 |
|---|---|---|
| [`repo-preflight`](skills/repo-preflight/SKILL.md) | 第一次接手專案 | 依 Node.js、Python、Rust、Go 設定列出檢查計畫，標示來源與衝突 |
| [`agent-cli`](skills/agent-cli/SKILL.md) | CLI 在自動化環境卡住或解析失敗 | 用無終端環境重現，檢查逾時、退出碼、JSON 及 NDJSON |
| [`pr-brief`](skills/pr-brief/SKILL.md) | 開 PR 前整理變更 | 根據正確的 Git 比較範圍，撰寫標題、行為差異與驗證結果 |
| [`skill-eval`](skills/skill-eval/SKILL.md) | 想知道技能精簡後是否仍有用 | 以相同任務比較完整版、精簡版與未裝技能的結果 |
| [`rust-dev`](skills/rust-dev/SKILL.md) | Rust 編譯錯誤、建置慢或空間不足 | 針對套件縮小驗證範圍，定位所有權和快取問題 |
| [`rust-guardrails`](skills/rust-guardrails/SKILL.md) | 同類錯誤反覆發生 | 用型別、Clippy 或 CI 攔下問題，在暫存副本驗證舊案例 |
| [`rust-verify`](skills/rust-verify/SKILL.md) | 解析器、unsafe 或並行程式難以驗證 | 選擇 proptest、Miri、loom 或 Kani，交代反例與驗證邊界 |

## 直接跑工具

下載或 clone 本專案後，在根目錄使用 Python 3.11 以上。以下兩個例子只用標準函式庫，不需要模型帳號。在只有 `python3` 的環境，請替換指令中的 `python`。

```sh
python skills/repo-preflight/scripts/preflight.py . --json
python skills/agent-cli/scripts/probe-cli.py --json -- python skills/repo-preflight/scripts/preflight.py . --json
```

第一行讀取目前目錄的設定與測試匯入項目。用本專案示範，會建議以下指令，尚未執行測試。

```json
{
  "checks": [
    {
      "command": "python -m unittest discover -s tests -v",
      "source": "unittest imports in tests/"
    }
  ],
  "warnings": []
}
```

第二行會實際執行第一個工具並檢查其輸出。預期 `stdout.format` 為 `json`，`findings` 為空陣列。換成自己的命令時請注意副作用，報告會保留參數與輸出尾端。

## 這個版本改了什麼

- 新增專案健檢與 PR 變更摘要。所有技能都提供繁中操作說明、中英觸發描述及 Codex 選單範例。進階參考資料保留英文。
- CLI 檢測支援原生 Windows 與 Linux，按原始位元組計算輸出大小，拒絕無效 UTF-8 和非法 JSON 常數。
- 評測支援跨平台 Python 檢查程式。重複檢查名稱會中止評分並指出紀錄位置，重新評分失敗時不會沿用本批舊分數。
- Rust 規則驗證改用暫存副本，保留使用者工作目錄。快取清理預設只預覽，限定快取標記和符合格式的目錄。

## 安裝與環境

<details>
<summary>Claude Code 外掛市集</summary>

加入市集，再挑需要的安裝指令執行。

```text
/plugin marketplace add and910805/agent-skills-tw
/plugin install repo-preflight@agent-skills-tw
/plugin install agent-cli@agent-skills-tw
/plugin install pr-brief@agent-skills-tw
/plugin install skill-eval@agent-skills-tw
/plugin install rust-dev@agent-skills-tw
/plugin install rust-guardrails@agent-skills-tw
/plugin install rust-verify@agent-skills-tw
```

</details>

<details>
<summary>手動安裝與相依工具</summary>

將需要的 `skills/<名稱>/` 完整複製至專案的 `.agents/skills/` 或 `.claude/skills/`。保留目錄結構。若已安裝同名技能，先確認需要哪個版本。

- Python 工具支援 Windows 與 Linux。PR 比較和技能評測需要 Git。
- 評測的 `prep`、`grade`、`report` 可離線執行。`run` 需要已登入的 Claude CLI 並會使用模型額度。
- Rust 輔助腳本以 Linux 或 WSL 的 Bash 執行。實際建置與驗證須備妥專案需要的 Rust 工具。

</details>

## 開發驗證

```sh
python -m pip install "PyYAML>=6,<7"
python scripts/check_skills.py
python -m unittest discover -s tests -v
```

Linux 另跑 `shellcheck skills/*/scripts/*.sh`。測試使用暫存專案與模擬快取，無須叫用付費模型。GitHub Actions 會在推送到 main 或提出 PR 時檢查兩個平台。

## 來源與授權

本專案以 [jackypan1989/skills](https://github.com/jackypan1989/skills/tree/023b53fd4797361a18bbb2ab4cafbfb521fe6bfe) 為基礎，包含 [and910805 的嚴格 JSON 修正](https://github.com/and910805/skills/commit/3895d96c9a58b5bfbc0e037207b341854f11c0f5)。保留原作者的 [MIT 授權](LICENSE) 和[延伸參考來源](CREDITS.md)。
