---
name: rust-dev
description: >
  開發與除錯 Rust，處理所有權、借用、非同步與 Cargo 建置效能，控制 CPU 與磁碟使用量。
  Work on Rust code, borrowing or lifetime errors, slow Cargo checks and build cache growth.
---

# Rust 開發與建置

先讀專案指引、根目錄和目標套件的 `Cargo.toml`，再確認 `rust-toolchain.toml`、`.cargo/config.toml` 與 CI 使用的 features 和 target。以專案設定為準。只讀審查不需要先編譯。

## 限縮編譯範圍

先確定有無現成的編譯程序、監看服務或會觸發 release 的開發指令。共用同一個建置目錄時循序執行，避免鎖定競爭。不同工作樹各自保留快取，以免重用到另一份原始碼的結果。

```sh
cargo check -p <crate> --message-format short
cargo test -p <crate> <filter>
cargo clippy -p <crate> --all-targets -- -D warnings
cargo fmt --check
```

- 開發中先用 `check`，需要執行檔時再建置。跨套件變更或 CI 要求時才擴大範圍。使用和正式流程一致的 `--target` 與 features，區分可在本機執行的測試和交叉編譯目標。
- 檢查測試名稱與實際通過數。最後依專案規範補跑整合檢查、Clippy 與格式驗證。若警告與本次修改無關，清楚指出原有狀態。
- 卡在 file lock 時先找出正在建置的程序。避免無條件清掉所有快取，針對有證據的單一套件評估 `cargo clean -p <crate>` 的成本。

## 從資料流排查錯誤

| 現象 | 先確認 |
|---|---|
| E0382 移動後使用 | 呼叫端是否仍然需要擁有資料？只讀操作可用 `&str`、`&[T]` 或借用結構 |
| E0499 或 E0502 借用衝突 | 能否縮小借用範圍、分開欄位或先算出必要的值 |
| E0597 生命週期不足 | 實際擁有資料的物件應存活到哪裡，能否把所有權交給回傳值 |
| Send 或 Sync 錯誤 | 哪個值跨越了 await 或執行緒邊界，能否先釋放鎖或縮小捕獲範圍 |

沿用專案錯誤型別，以 `Result` 傳遞可恢復錯誤。需要複製資料時說明成本與所有權需求。新增依賴前確認標準庫與現有依賴足不足夠。對 `unsafe` 區塊記錄成立的前提。效能修正用相同條件比較前後結果。

## 磁碟與速度

需要調整 profile、平行工作數、rust-analyzer 或磁碟用量時，讀取 [建置效能指南](references/build-perf.md)。在 Linux 或 WSL 可用 [sweep-units.sh](scripts/sweep-units.sh) 預覽符合目錄格式的舊快取。

```sh
bash "<skill-dir>/scripts/sweep-units.sh" --days 14 target
```

先確定建置已停止且檔案系統有記錄存取時間。腳本會檢查快取標記與路徑。若預覽包含仍在使用的單元，先停止。只有在清理已獲授權且核對過預覽時才加上 `--delete`。
