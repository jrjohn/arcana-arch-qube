# README 承諾閘 (rule `readme-claims`, #23)

arcana 是公開給所有人用的基礎架構：README 寫的每一項功能都必須真的做到。2026-12 的架構審查發現
README 宣稱的 circuit breaker、WASM plugin、SSR（cloud-rust）、CRDT 同步（desktop-rust）都是
「寫了程式但沒有接上」——程式存在、測試存在，但沒有任何非測試程式呼叫它。這條規則讓每次 CI 建置
自動比對 README 與程式碼。

## 對照檔 `docs/readme-claims.yaml`

每個 repo 在 `docs/readme-claims.yaml` 放一份機器可讀的對照檔：

```yaml
version: 1
claims:
  - id: circuit-breaker                # 唯一 id
    readme: "Circuit breaker"           # README 原文片段（必須逐字出現在 README）
    wired:                              # 證明有接上的符號
      - symbol: CircuitBreaker
        from: src/di/container.rs       # 可選：入口檔（DI 註冊檔、main）必須直接引用這個符號
      - symbol: with_circuit_breaker    # 字串簡寫 = 只有 symbol
    tests:                              # 測試：路徑（含 / 或副檔名）必須存在；
      - tests/resilience_test.rs        #       名稱必須出現在某個測試檔裡
      - circuit_opens_after_failures
  - id: wasm-plugins
    readme: "WASM plugin system"
    status: experimental                # README 同一行必須標「實驗中」或「Experimental」
    tests: []
non_features:                           # 功能段落裡不是功能宣稱的項目（必須寫理由，會列在報告）
  - readme: "See docs/ for details"
    reason: 導覽連結，不是功能
```

## 檢查內容（任一失敗 = 違規，severity critical，擋建置）

| | 檢查 | 違規訊息開頭 |
|---|---|---|
| a | README「功能清單」的每一項都要被某條 claim（或 non_features）的 `readme` 片段涵蓋 | `README 功能沒有對照` |
| b | `wired` 每個符號：要有定義，且在**定義它的檔案以外、非測試程式碼**裡被引用；有 `from` 時該入口檔必須直接引用 | `沒接上` |
| b | `tests` 每項要存在 | `測試不存在` |
| b | 沒有 `wired` 的 claim 必須 `status: experimental` | `沒有 wired 證據` |
| c | `readme` 片段必須逐字出現在 README（README 改了、對照檔沒跟上就會抓到） | `對照檔的原文不在 README` |
| c | `status: experimental` 的那一行 README 要有「實驗中 / Experimental」 | `標實驗中但 README 沒標` |
| 3 | 有 `--junit` 時，claim 的每個測試都要在這次 CI 的 JUnit 結果裡出現且通過 | `這次 CI 沒有跑到/沒通過` |

### 「功能清單」怎麼認

README 中標題含 `Feature`、`功能`、`特色`、`Capabilit`、`Highlights` 的段落（到下一個同級或
更高級標題為止）裡：

- 每個項目符號（`-`、`*`、`+`、`1.`），含巢狀項目；
- 每個表格的資料列（略過表頭與分隔列）。

一項被「涵蓋」= 某條 claim 的 `readme` 片段出現在該項文字中（比對前去掉 markdown 標記、大小寫不分）。

### 「接上」怎麼認

- 定義：檔案中有 `fn|struct|class|trait|interface|func|def|enum|type|object|fun|impl|const|let|var|val SYMBOL`
  或 `SYMBOL = ` / `SYMBOL(...) {` 這類定義寫法的檔案。
- 引用：符號以完整單字出現在**定義檔以外**的非測試原始檔中。測試檔判定與其他規則相同
  （`tests/`、`test/`、`__tests__/`、`*.spec.*`、`*.test.*`、`*_test.*`、`mock`、`fixture`、
  `tests.rs`），Rust 的 `#[cfg(test)]` 區塊視為測試程式碼。
- Rust 路徑：`crate::模組::Item` 只認 crate（`arcana_sync` → `Cargo.toml` 的 `name = "arcana-sync"`
  所在資料夾），模組段落不強制（`pub use` 重新匯出很常見）；`Type::method` 必須在 `impl … Type`
  或 `trait Type` 區塊內有 `fn method`。
- 檔案路徑（`scripts/ci-check.sh`）：檔案存在，且有其他非測試、非文件的檔案（含 `Jenkinsfile`、
  `.github/`）提到它的檔名。
- 測試寫 `檔案::測試名`：檔案可從 repo 根或 workspace 資料夾起算（`arcana-app/src/x.rs` 對到
  `crates/arcana-app/src/x.rs`，須唯一），該檔的測試程式碼內要有 `fn 測試名`。
- 限制：這是文字比對，不是呼叫圖。`from` 只檢查入口檔**直接**提到符號，不追遞移可達性。
  同名符號可能讓引用誤判為已接上——宣稱時請用夠具體的符號名（型別名、註冊函式名）。

## 沒有對照檔

規則判**違規**（critical，擋建置），報告與 `--ci` 輸出都以 `README CLAIMS NOT CHECKED` 大字標示。

v0.7.0 文件就寫了「沒有對照檔改判違規」，但程式一直到 v0.7.5 都還是判 NOT EVALUATED（不計分）——
缺檔的專案照樣 PASS 100，是假綠燈。v0.7.6 起真正實作。README 沒有功能清單的專案寫
`version: 1` + `claims: []` 即可（空清單會被 (a) 檢查：README 功能段落有項目就會報沒有對照）。

## `--junit`

```bash
arch-qube scan . -f rust --ci --junit target/nextest/junit.xml --junit build/test-results/*.xml
```

可重複指定。claim 的測試：名稱 → 某個 `<testcase name>` 含此名稱；路徑 → 某個 testcase 的
`file` / `classname` 含檔名主幹。必須出現且沒有 `<failure>`、`<error>`、`<skipped>`。
不提供 `--junit` 時只檢查測試「存在」。
