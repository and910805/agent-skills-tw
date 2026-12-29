# Agent Skills TW

**and910805** · 8 個繁體中文開發技能 · [升級指南](UPGRADE.md) · [版本下載](https://github.com/and910805/agent-skills-tw/releases/latest)

[![跨平台測試](https://github.com/and910805/agent-skills-tw/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/and910805/agent-skills-tw/actions/workflows/check.yml)
[![MIT](https://img.shields.io/badge/license-MIT-147766)](LICENSE)

這次改動該跑哪些測試？昨天失敗的案例，今天真的修好了嗎？Agent Skills TW 把這些問題拆成可重跑的本機檢查。你可以在 Codex、Claude Code 裡用中文提出要求，也可以直接把工具接進 CI。

## 安裝

在專案目錄選擇要使用的技能。

```sh
npx skills add and910805/agent-skills-tw
```

只想先試兩個常用技能，可指定安裝到 Codex。

```sh
npx skills add and910805/agent-skills-tw --agent codex --skill repo-preflight pr-brief
```

> 用 `$repo-preflight` 看看這個專案的前端和 API 各怎麼跑測試。先給我指令和依據。
>
> 用 `$pr-brief` 比較這個分支與 main。排除還沒提交的變更，整理成繁中 PR 草稿。

## 選擇技能

| 想回答的問題 | 技能 | 實際輸出 |
|---|---|---|
| 這個專案怎麼測？ | [repo-preflight](skills/repo-preflight/SKILL.md) | 依目錄列出候選指令、設定來源、鎖檔衝突 |
| CLI 在 CI 上能正常跑嗎？ | [cli-contract](skills/cli-contract/SKILL.md) | 每個案例的退出碼、逾時、JSON 欄位與錯誤格式 |
| 測試變綠是因為少跑了一項嗎？ | [test-delta](skills/test-delta/SKILL.md) | 配對 JUnit XML，列出新失敗、持續失敗、修復、跳過與漏跑 |
| PR 究竟包含哪些變更？ | [pr-brief](skills/pr-brief/SKILL.md) | Git 比較基準、改名與檔案清單，再依證據整理草稿 |
| 技能改版後，哪幾題退步了？ | [eval-matrix](skills/eval-matrix/SKILL.md) | 按題目及次數配對，列出通過率、退步案例、token 與費用差 |
| 哪些 crate 也會受牽連？ | [cargo-plan](skills/cargo-plan/SKILL.md) | 反向相依、整合測試入口、建置目錄用量 |
| 新測試真能抓到舊錯誤嗎？ | [rust-regression](skills/rust-regression/SKILL.md) | 在兩份暫存副本比對指定失敗訊息與修復後結果 |
| 該測哪些邊界與執行緒情境？ | [rust-test-map](skills/rust-test-map/SKILL.md) | 測試設計及可獨立編譯的 Rust 配額範例 |

## 本機試跑

使用 Python 3.11 以上版本，無須模型帳號或額外 Python 套件。只有 `python3` 指令的環境請替換下方的 `python`。

```sh
git clone https://github.com/and910805/agent-skills-tw.git
cd agent-skills-tw
python demo.py
```

[示範程式](demo.py) 在暫存目錄建立三個小專案，再用隨附的合成資料跑五個工具。以下數字只示範報告格式。

```text
Agent Skills TW   ·   本機示範，使用合成資料
  專案目錄    crate、front、service
  受影響套件  basket
  CLI 測試    3 項通過
  測試差異    修復 1 項，新增 1 項
  配對評測    基準版 2/4，候選版 3/4
```

## 實際使用

以下路徑以儲存庫根目錄為準。工具也能從安裝後的單一技能目錄獨立執行。

**規劃檢查**　找出三層內的 Node.js、Python、Rust 或 Go 專案。只讀取檔案，尚未執行建議的測試。

```sh
python skills/repo-preflight/scripts/preflight.py . --depth 3 --json
```

**批次測試 CLI**　執行[三個範例案例](skills/cli-contract/examples/suite.json)，包含成功、逐行 JSON 與預期失敗。測試會啟動實際命令，請先確認案例與執行環境。

```sh
python skills/cli-contract/scripts/contract.py --suite skills/cli-contract/examples/suite.json --json
```

**比對兩份測試報告**　可將範例替換為同一平台、相同測試範圍的 JUnit XML。預設在新增失敗、漏跑或新跳過時回傳 1。加上 `--strict` 也會攔下持續失敗。

```sh
python skills/test-delta/scripts/delta.py skills/test-delta/examples/before.xml skills/test-delta/examples/after.xml
```

<details>
<summary>在 Claude Code 安裝</summary>

先加入市集，再選擇需要的技能。

```text
/plugin marketplace add and910805/agent-skills-tw
/plugin install repo-preflight@agent-skills-tw
/plugin install cli-contract@agent-skills-tw
/plugin install test-delta@agent-skills-tw
/plugin install pr-brief@agent-skills-tw
/plugin install eval-matrix@agent-skills-tw
/plugin install cargo-plan@agent-skills-tw
/plugin install rust-regression@agent-skills-tw
/plugin install rust-test-map@agent-skills-tw
```

</details>

<details>
<summary>手動安裝、工具需求與限制</summary>

將需要的 `skills/技能名稱/` 完整複製到專案的 `.agents/skills/` 或 `.claude/skills/`，保留子目錄。安裝前先確認同名目錄沒有自訂修改。

- 所有 Python 工具只使用標準函式庫。PR 摘要需 Git，Rust 回歸重播需 Cargo、鎖檔及本機相依快取。
- CLI 測試和 Rust 重播會執行程式，請使用可信任的專案與輸入。Windows CLI 逾時只保證終止直接子程序。
- 技能評測處理已保存的回覆或評分，不會啟動付費模型。逐字與 JSON 比對適合有明確標準答案的任務。

</details>

<details>
<summary>執行完整測試</summary>

```sh
python -m pip install "PyYAML>=6,<7"
python -m unittest discover -s tests -v
python demo.py --json
```

PyYAML 只用在技能封裝測試。沒有 Rust 工具鏈時會略過真實編譯的回歸重播。GitHub Actions 會在 Ubuntu、Windows 與 macOS 測試，並在 Ubuntu 編譯和執行 Rust 範例。

</details>

## 授權

Agent Skills TW 2.x 由 [and910805](https://github.com/and910805) 維護，採用 [MIT](LICENSE) 授權。舊版指令與版本差異見[升級指南](UPGRADE.md)。
