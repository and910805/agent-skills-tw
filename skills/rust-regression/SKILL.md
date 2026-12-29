---
name: rust-regression
description: "從真實 Rust 缺陷縮出最小回歸測試，在修正前後的暫存副本核對同一個失敗訊號，再決定保留哪條規則。Replay a reported Rust bug in disposable copies, verify exact test evidence and choose a regression guard."
---

# 用同一個失敗案例驗證修正

先取得可信的修正前、修正後兩份本機原始碼，確認套件、功能、平台和工具鏈相同。保留使用者的未提交變更。若只有一個版本，先留下可執行的測試與單側結果，明確說明仍缺哪一側證據。

## 從事件寫出最小案例

1. 記下觸發輸入、必要的前置狀態、實際症狀和契約允許的結果。去除識別資料。先重現原始事件，再逐一刪掉無關步驟，每次核對同一個症狀。
2. 優先從公開 API 觀察。選一個能辨認該錯誤的斷言訊息，避免只比對 `panic`、行號或整段堆疊。先確認修正前也能編譯該測試。
3. 在專案外建立單檔 `probe.rs`。以下假設 `quota::Quota` 的契約要求拒絕零額度申請。依實際 API 替換範例。

```rust
#[test]
fn reject_empty() {
    let quota = quota::Quota::new(3);
    assert!(!quota.claim(0), "empty request accepted");
    assert_eq!(quota.left(), 3, "rejection changed balance");
}
```

## 在拋棄式副本重播

從技能目錄執行。`--member` 指向兩份工作區內相同的相對套件目錄，根套件可省略。`--case` 必須是完整的測試函式名稱，包含模組路徑。

```sh
python scripts/replay.py ../before ../after --member crates/quota --probe ../probe.rs --case reject_empty --signature "empty request accepted" --repeat 2
```

需要 Python 3.11 以上、Cargo、本機工具鏈、可用的 `Cargo.lock` 及完整相依快取。每輪各建立全新副本與建置目錄，將相同測試加到 `tests/local_regression_probe.rs`，執行限定套件、目標和 `--exact` 名稱的 `cargo test --offline --locked`。預設兩輪，結束時清除副本。工具只輸出各輪狀態與結論。

只對可信程式執行。暫存目錄無法隔離建置腳本、測試程式或絕對路徑的副作用。若需要外部服務或有寫入實際資料的風險，改用已有隔離措施的測試環境。副本略過 `.git`、`.hg`、`.svn`、`target` 與 `.env`，遇到連結、特殊檔案、目標同名或停用自動整合測試時停止。依賴這些項目、外部路徑、自訂測試框架或特定功能旗標的專案，需改用專案既有的隔離流程。

| 結論 | 解讀與下一步 |
| --- | --- |
| `regression-covered`，代碼 0 | 每輪舊版皆在指定案例出現預期訊息，新版皆通過。保留該案例，補跑所屬套件的其他測試。 |
| `not-reproduced`、`still-failing`、`new-failure`，代碼 1 | 分別代表兩版皆通過、兩版皆出現同一錯誤、只有新版出錯。回查原始輸入、修正範圍或新引入的變更。 |
| `unstable`，代碼 1 | 同一版本的結果在各輪不同。固定亂數、時鐘和執行順序後再核對。 |
| `inconclusive` 或工具錯誤，代碼 2 | 零筆、忽略、編譯失敗、其他錯誤訊息或無法辨識的輸出都不足以判定。另在可信副本檢查 Cargo 原始輸出。 |

## 決定長期保留的規則

單一邊界錯誤保留一個具名反例與相鄰合法值。多筆事件共享同一契約時，用案例表檢查每次拒絕後餘額不變。只有特定交錯順序才失敗時，改用同步點控制順序，避免靠重跑碰運氣。回報兩份版本識別、測試名稱、各輪結果、建議規則與尚未驗證的條件。單一案例通過只支持該案例。
