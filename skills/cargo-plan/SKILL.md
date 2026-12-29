---
name: cargo-plan
description: "依 Rust 工作區的變更路徑或套件名稱安排 Cargo 測試、找出受影響的相依套件，並估算 target 目錄大小。Plan focused Cargo workspace checks, inspect downstream path dependencies and estimate local build output size offline."
---

# 從一處變更排出 Cargo 測試順序

先確認使用者關心的是哪個套件、哪份改動，或哪個編譯目錄。找出最外層包含 `[workspace]` 的 `Cargo.toml`。單一套件則使用其目錄。以下指令從技能目錄執行，`../repo` 代表專案根目錄。

```sh
python scripts/cargo_plan.py ../repo --changed crates/parser/src/token.rs
python scripts/cargo_plan.py ../repo -p parser -p formatter --json
python scripts/cargo_plan.py ../repo --footprint
```

需要 Python 3.11 以上。程式只讀取檔案，無須安裝 Rust。`--changed` 可重複，路徑以工作區根目錄為準，已刪除的檔案也能指定。`-p` 使用 `package.name`。兩種選法擇一，省略時列出所有找到的套件。

## 排定執行範圍

1. 先讀 `warnings`。根目錄的 `Cargo.lock`、`Cargo.toml`、工具鏈設定及無法歸屬的變更會擴大到全部套件。若多個套件共同使用產生器或資料檔，另查 `build.rs`、`include!` 和專案 CI 設定，將讀取這些檔案的套件加入計畫。
2. `distance` 為 0 的套件先跑。1 代表直接依賴它的套件，之後依最短相依距離增加。核對 `path_dependencies`，說明測試為何需要擴大。只有內部實作改動時先給最小指令，公開型別、巨集或建置輸出改動則列出後續驗證順序。
3. `integration_tests` 是候選目標。先確認測試名稱、必要功能及平台條件。若變更只觸及 parser 的 UTF-8 解碼，且工作區有 `tests/decode.rs`，可在工作區根目錄依序執行下列指令。

```sh
cargo test --locked --offline -p parser --test decode -- --list
cargo test --locked --offline -p parser --test decode -- utf8::reject_truncated --exact
cargo test --locked --offline -p parser
```

只規劃時提供指令即可。實際執行前確認專案可信、鎖檔可用且依賴已快取。Cargo 會編譯並執行程式碼。若找不到指定案例，回頭核對清單，勿將零筆測試算成通過。

## 判讀空間與限制

`--footprint` 加總工作區 `target/` 下的一般檔案長度，依前兩層目錄分組。先列出最大項目、位元組數和無法讀取的項目數，再確認 `CARGO_TARGET_DIR`、Cargo 設定及共用快取。連結會跳過，硬連結可能重複計算，數字僅代表檔案長度。保留現有快取。

靜態分析依本機 `path` 關係推估，包含繼承、改名、可選、建置、開發與平台條件相依。它不解析實際啟用的功能、`[patch]`、外部來源或自訂工作區配置。結果有疑義時，在可信且快取齊備的環境以 `cargo metadata --format-version 1 --locked --offline` 核對。回報時分開列出建議指令、實際執行結果和仍未涵蓋的情境。
