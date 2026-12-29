**繁體中文** · [English](README.en.md)

# ![Agent Skills TW](docs/assets/agent-skills-tw.webp "台灣藍鵲與沿著山稜延伸的 Git 分支")

[![測試狀態](https://github.com/and910805/agent-skills-tw/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/and910805/agent-skills-tw/actions/workflows/check.yml)
[![最新版本](https://img.shields.io/github/v/release/and910805/agent-skills-tw?label=release)](https://github.com/and910805/agent-skills-tw/releases/latest)
[![MIT](https://img.shields.io/badge/license-MIT-147766)](LICENSE)

**給 Codex 和 Claude Code 的 8 個開發技能，支援繁體中文與英文。** 請助理找出該跑的測試、比對兩次 CI 結果，或根據實際變更撰寫 PR 草稿。隨附的 Python 工具也能在終端機獨立執行。

[本機試跑](#本機試跑) · [安裝技能](#安裝技能) · [技能一覽](#技能一覽) · [整合到 CI](#整合到-ci) · [升級指南](UPGRADE.md)

## CI 從 2/3 變成 4/4，修好了幾項？

**只修好 1 項，另 1 項是新增的測試。** 在隨附的購物車範例中，[`test-delta`](skills/test-delta/SKILL.md) 依測試套件、類別和案例名稱比對兩份 JUnit XML。

| 測試案例 | [上次](skills/test-delta/examples/before.xml) | [這次](skills/test-delta/examples/after.xml) | 判讀 |
|---|---|---|---|
| `Price.rounds_total` | 失敗 | 通過 | 已修復 |
| `Stock.back_order` | 無此案例 | 通過 | 新增 |
| `Price.empty_cart` | 通過 | 通過 | 維持通過 |
| `Stock.last_item` | 通過 | 通過 | 維持通過 |

如果 `rounds_total` 這次被跳過或從報告消失，工具會分別標成 `now_skipped` 或 `missing`，並回傳退出碼 `1`。你可以在合併前先查清楚原因。

## 本機試跑

需要 Git 和 Python 3.11 以上版本。這個示範使用合成資料，無須安裝 AI 助理、登入模型帳號或下載 Python 套件。若你的環境使用 `python3`，請替換下方的 `python`。

```sh
git clone https://github.com/and910805/agent-skills-tw.git
cd agent-skills-tw
python demo.py --lang zh-TW
```

[`demo.py`](demo.py) 會在暫存目錄建立三個小專案，依序執行五個工具。

```text
Agent Skills TW   ·   本機示範，使用合成資料
  專案目錄    crate、front、service
  受影響套件  basket
  CLI 測試    3 項通過
  測試差異    修復 1 項，新增 1 項
  配對評測    基準版 2/4，候選版 3/4
```

想看開頭的逐項差異？在同一個目錄執行以下指令，將 `--lang zh-TW` 換成 `--lang en` 就能看英文報告。

```sh
python skills/test-delta/scripts/delta.py --lang zh-TW skills/test-delta/examples/before.xml skills/test-delta/examples/after.xml
```

## 安裝技能

回到你要開發的專案目錄，選擇下列其中一種安裝方式。只需命令列工具的話，直接用上面下載的原始碼即可。

### Codex

已安裝 Node.js 和 `npx` 的使用者，可以先裝「專案健檢」與「PR 變更摘要」。

```sh
npx skills add and910805/agent-skills-tw --agent codex --skill repo-preflight pr-brief
```

安裝後，可以在 Codex 試試這兩個請求。

> 用 `$repo-preflight` 找出前端和 API 各自的測試指令。列出執行目錄和依據，先不要跑測試。

> 用 `$pr-brief` 比較目前分支和 `main`，排除未提交的修改。把已通過的測試和還沒驗證的項目分開寫。

要選擇其他技能或助理，可執行 `npx skills add and910805/agent-skills-tw`。

### Claude Code

在 Claude Code 加入外掛市集，再安裝需要的技能。以下以比對測試報告為例。

```text
/plugin marketplace add and910805/agent-skills-tw
/plugin install test-delta@agent-skills-tw
```

<details>
<summary>其他七個技能的安裝指令</summary>

```text
/plugin install repo-preflight@agent-skills-tw
/plugin install cli-contract@agent-skills-tw
/plugin install pr-brief@agent-skills-tw
/plugin install eval-matrix@agent-skills-tw
/plugin install cargo-plan@agent-skills-tw
/plugin install rust-regression@agent-skills-tw
/plugin install rust-test-map@agent-skills-tw
```

</details>

### 手動安裝

| 下載 v2.1.0 | 解壓後將需要的技能資料夾複製到 |
|---|---|
| [Codex ZIP](https://github.com/and910805/agent-skills-tw/releases/download/v2.1.0/agent-skills-tw-codex-2.1.0.zip) | 專案的 `.agents/skills/` |
| [Claude Code ZIP](https://github.com/and910805/agent-skills-tw/releases/download/v2.1.0/agent-skills-tw-claude-code-2.1.0.zip) | 專案的 `.claude/skills/` |

請複製整個技能資料夾。以 Codex 為例，安裝後應同時看到 `.agents/skills/test-delta/SKILL.md` 和 `.agents/skills/test-delta/scripts/`。可用 [SHA-256 校驗值](https://github.com/and910805/agent-skills-tw/releases/download/v2.1.0/SHA256SUMS.txt) 核對下載檔案。已有同名技能時，請先比對自訂內容再合併。

## 技能一覽

每個技能只要裝一次。助理會依提問語言選用指引，也可以直接指定「請用英文寫 PR，並用繁體中文說明變更」。點選技能名稱查看雙語入口，或直接讀中文指南。

| 技能 | 你可以這樣問 | 工具會做什麼 |
|---|---|---|
| [`repo-preflight`](skills/repo-preflight/SKILL.md) · [中文指南](skills/repo-preflight/GUIDE.zh-TW.md) | 這個專案的前端和 API 分別怎麼測？ | 讀取 Node.js、Python、Rust、Go 設定，列出候選指令與鎖檔衝突 |
| [`cli-contract`](skills/cli-contract/SKILL.md) · [中文指南](skills/cli-contract/GUIDE.zh-TW.md) | 缺少參數時，CLI 有正確回報錯誤嗎？ | 執行指定命令，檢查退出碼、逾時、JSON 或 NDJSON 欄位及錯誤輸出 |
| [`test-delta`](skills/test-delta/SKILL.md) · [中文指南](skills/test-delta/GUIDE.zh-TW.md) | 這次 CI 有哪些測試漏跑了？ | 比對兩份 JUnit XML，分開列出失敗、修復、跳過與缺少的案例 |
| [`pr-brief`](skills/pr-brief/SKILL.md) · [中文指南](skills/pr-brief/GUIDE.zh-TW.md) | 幫我寫 PR，排除還沒提交的修改。 | 讀取 Git 差異清單，讓助理依變更與測試證據整理草稿 |
| [`eval-matrix`](skills/eval-matrix/SKILL.md) · [中文指南](skills/eval-matrix/GUIDE.zh-TW.md) | 新版通過率更高，哪些題目反而退步了？ | 逐題比對已保存的回覆或評分，計算通過率、token 用量與費用差 |
| [`cargo-plan`](skills/cargo-plan/SKILL.md) · [中文指南](skills/cargo-plan/GUIDE.zh-TW.md) | 改了 parser，還要測哪些 crate？ | 讀取 Cargo 設定，沿本機路徑相依關係找出受影響的套件 |
| [`rust-regression`](skills/rust-regression/SKILL.md) · [中文指南](skills/rust-regression/GUIDE.zh-TW.md) | 這個測試能重現修正前的錯誤嗎？ | 在兩份暫存副本執行同一個 Cargo 測試，核對預期失敗訊息 |
| [`rust-test-map`](skills/rust-test-map/SKILL.md) · [中文指南](skills/rust-test-map/GUIDE.zh-TW.md) | 多個執行緒同時扣額度，怎麼驗證不會超扣？ | 設計邊界、狀態序列與並行情境，附可編譯的 [Rust 範例](skills/rust-test-map/examples/quota.rs) |

> [!NOTE]
> `cli-contract` 和 `rust-regression` 會執行你提供的程式，請先確認命令與專案可信。Windows 上 CLI 逾時只保證終止直接啟動的程序。Rust 重播需要 Cargo、`Cargo.lock` 和已快取的相依套件。

## 整合到 CI

七個 Python 工具都支援 `--lang zh-TW` 與 `--lang en`。請把語言選項放在腳本名稱之後、子命令之前。語言不影響 JSON 欄位或退出碼。`replay.py` 預設輸出 JSON，另加 `--text` 可閱讀文字報告。Python、Git 與作業系統產生的部分提示可能仍以英文顯示。

下列指令從本儲存庫根目錄執行。將範例檔換成專案資料，就可以用退出碼決定是否讓檢查通過。

<details>
<summary><strong>比對 JUnit 報告</strong> · 避免把漏跑當成修復</summary>

先確認兩份報告的平台、篩選條件與分片範圍一致。測試改名時，舊名稱可能顯示為漏跑，新名稱則列為新增。

| 退出碼 | 意義 |
|---|---|
| `0` | 通過所選規則。預設允許兩次都失敗的案例 |
| `1` | 有新增失敗、漏跑或新跳過的案例。加上 `--strict` 也會攔下持續失敗 |
| `2` | 輸入無法比較，例如空報告或重複案例 |

```sh
python skills/test-delta/scripts/delta.py skills/test-delta/examples/before.xml skills/test-delta/examples/after.xml --strict --json
```

</details>

<details>
<summary><strong>批次測試 CLI</strong> · 同時驗證成功與預期失敗</summary>

```sh
python skills/cli-contract/scripts/contract.py --suite skills/cli-contract/examples/suite.json --json
```

[測試清單](skills/cli-contract/examples/suite.json)的第三個案例預期退出碼為 `2`，並要求標準錯誤輸出包含 JSON 欄位 `error`。兩項都符合且標準輸出為空時，這個案例就算通過。

</details>

<details>
<summary><strong>比較兩版技能</strong> · 找出總分看不出的失敗</summary>

```sh
python skills/eval-matrix/scripts/matrix.py --lang zh-TW compare skills/eval-matrix/examples/plan.json skills/eval-matrix/examples/runs.json
```

示範的通過數從 2/4 升到 3/4，但「兩版皆失敗」仍列出 `empty` 第 2 次。查看[原始回覆](skills/eval-matrix/examples/responses.json)會看到候選版回傳了 `null`，而題目要求空陣列 `[]`。預設要求配對完整且沒有退步。加上 `--min-pass-pct 90` 時，這份範例會因未達門檻而回傳 `1`。

</details>

## 開發與驗證

Python 腳本只用標準函式庫。執行完整測試時，封裝檢查另外需要 PyYAML。

```sh
python -m pip install "PyYAML>=6,<7"
python -m unittest discover -s tests -v
python demo.py --json
```

缺少 Rust 工具鏈時會略過 Cargo 實測。[GitHub Actions](https://github.com/and910805/agent-skills-tw/actions/workflows/check.yml) 涵蓋 Ubuntu、Windows 和 macOS，另在 Ubuntu 編譯並執行 Rust 範例。

---

[and910805](https://github.com/and910805) 維護 · [MIT 授權](LICENSE) · [升級指南](UPGRADE.md) · [回報問題](https://github.com/and910805/agent-skills-tw/issues)
