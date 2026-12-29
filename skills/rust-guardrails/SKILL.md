---
name: rust-guardrails
description: >
  把 Rust 專案反覆出現的錯誤轉成型別限制、Clippy 規則或 CI 回歸檢查，重播過去案例確認成效。
  Turn repeated Rust mistakes into project-specific compiler, Clippy or CI checks.
---

# Rust 防回歸規則

先從使用者指出的錯誤開始。若要盤點專案，查看 `git log --oneline --grep=fix -i -n 50`、既有例外和審查意見。記下實際發生的條件、影響與修正提交。重複出現或使用者明確要求的行為，才適合升級成專案規則。

## 選擇限制方式

從能避免錯誤的設計開始，衡量誤判、遷移成本和現有 API 相容性。選一個能可靠涵蓋案例的方法。

| 優先考量 | 適用情境 |
|---|---|
| 1. 收斂入口 | 刪除重複路徑、降低可見性、移到沒有不必要依賴的 crate |
| 2. 型別約束 | 私有欄位、newtype、enum 或 typestate 能排除非法狀態 |
| 3. 內建 lint | rustc 或 Clippy 已有符合實際錯誤的規則 |
| 4. 專案禁用清單 | 特定方法、型別、巨集或欄位只允許透過專案封裝使用 |
| 5. 測試或 CI | 涉及執行結果、依賴或跨檔案行為 |
| 6. 文字指引 | 仍需要人的情境判斷 |

[規則範例](references/recipes.md) 包含各層示範。採用 workspace lint 時確認各成員有繼承。新增 Clippy 設定後確認受影響的套件確實重查。既有違規可分階段遷移，例外要限縮到必要位置並記錄原因。錯誤訊息應告知可用的替代方式。

## 重現並驗證

先確認規則已在本機 HEAD。未提交的修改不會進入以下檢查。使用 Linux 或 WSL，將佔位符換成實際值。

```sh
bash "<skill-dir>/scripts/prove-guard.sh" <fix-commit> 'disallowed method' -- \
  cargo clippy -p <crate> --all-targets -- -D warnings
```

[prove-guard.sh](scripts/prove-guard.sh) 在獨立的暫存副本驗證 HEAD 通過，再反轉修正提交的 Rust 變更，確認同一指令因預期訊息而失敗。兩次檢查共用新的暫存建置目錄，可能需要重新編譯。請使用可信任的檢查命令和專案相對路徑。暫存副本不會隔離命令對外部服務的操作。

- 若反轉會同時拿掉規則，或原提交已無法套用，將只重現錯誤的 patch 檔路徑放在第一個參數。選能辨認這條規則的完整訊息，避免泛用字串。
- 退出碼 0 表示反例被攔下，1 代表驗證未成立，2 代表無法完成檢查。基準本身失敗、無關的編譯錯誤或檢查修改了追蹤檔案時，應先釐清原因。
- 若規則仍在草稿階段，可在另一份暫存副本比較正反例。不要為了測試而擅自提交或移動使用者的變更。

回報原始案例、採用的規則、正反例結果和未覆蓋的 target 或 feature 組合。
