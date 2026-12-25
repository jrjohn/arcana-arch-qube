# 後續計畫:靜態檢查改用 tree-sitter

狀態:**import 解析已改用 tree-sitter**(步驟 1–3;實作在 `services/parsing/tree_sitter_imports.py`,
載不到 grammar 時退回 regex 並在報告標示);**步驟 4、5 尚未做**。以下是當初的提案原文,檔案路徑為
分層重構前的位置。

## 現況(為什麼要改)

規則 YAML 的 `ast_checks`、報告的 `check_type: "ast"` 名稱沿用至今,但實作不是語法樹:

- import 解析:每個 profile 一條 `import_pattern` regex(`scanners/import_graph.py::_parse_file_imports`);
  Rust 靠手寫 `use` 展開器,Java 只把 `a.b.c` 轉成路徑(`scanners/parsers/java.py`)。
- 內容檢查(`scanners/content_checks.py`):逐行 regex(DB 存取、交易標註、handler 簽章、函式長度)。

已知會漏/誤判:多行 import、巨集與條件編譯、re-export(`pub use`)、字串與註解中的關鍵字、
Python 縮排判斷函式長度、TypeScript 的 type-only import。

## 目標

用 tree-sitter(`py-tree-sitter` + 各語言 grammar wheel)取代 regex,讓 `CheckType.AST` 名實相符。

## 步驟(依依賴順序)

1. **對照基準**:對 14 個艦隊 repo 存下目前的 import 邊清單與違規清單(JSON),作為遷移後比對的基準。
2. **解析層抽象**:`scanners/parsers/` 定義 `ImportExtractor` 介面(`extract(path) -> list[(line, target)]`),
   現有 regex 實作包成 `RegexImportExtractor`,行為不變。
3. **逐語言換成 tree-sitter**(先 TypeScript/Java/Kotlin/Rust 這四個艦隊主力,再 Go/Swift/Python/C/ArkTS),
   每換一個語言:跑步驟 1 的基準比對,新多出/消失的邊逐條判讀,誤判寫成回歸測試。
4. **內容檢查改走語法樹**:函式長度/複雜度改用節點範圍、DB 與交易標註只看程式碼節點(排除字串/註解)。
5. **改名**:全部語言換完後,才把 `CheckType.AST` 的說明與報告標註改回「AST」;在那之前報告 meta 的
   `static_analysis` 欄位維持「import-graph (regex)」。

## 成功標準

- 基準比對的每一條差異都有判讀紀錄(真漏抓 / 真誤判 / 解析器錯)。
- 既有回歸測試全過;新增「多行 import」「re-export」「字串內關鍵字」三類測試,舊 regex 版失敗、新版通過。
- 艦隊 14 repo 分數變動逐條可解釋,才可調 `tools/arch-qube.version`。
