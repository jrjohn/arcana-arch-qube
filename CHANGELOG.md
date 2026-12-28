# Changelog

## [0.8.4](https://github.com/jrjohn/arcana-arch-qube/compare/v0.8.3...v0.8.4) (2026-12-28)


### Bug Fixes

* scan Shared/ of stm32, and one LRU cache is a memory cache ([#65](https://github.com/jrjohn/arcana-arch-qube/issues/65)) ([57204de](https://github.com/jrjohn/arcana-arch-qube/commit/57204de519c5079b09e07a5de82ea72b9a610e51))

## [0.8.3](https://github.com/jrjohn/arcana-arch-qube/compare/v0.8.2...v0.8.3) (2026-12-28)


### Bug Fixes

* look up C++ includes in the project and give esp32 a view layer ([#61](https://github.com/jrjohn/arcana-arch-qube/issues/61)) ([22a4e3d](https://github.com/jrjohn/arcana-arch-qube/commit/22a4e3da6c81e9aeb6ae078f361d846d6cbcb1aa))

## [0.8.2](https://github.com/jrjohn/arcana-arch-qube/compare/v0.8.1...v0.8.2) (2026-12-28)


### Bug Fixes

* a plugin that serves no endpoint has no request handlers to judge ([#62](https://github.com/jrjohn/arcana-arch-qube/issues/62)) ([1041e3e](https://github.com/jrjohn/arcana-arch-qube/commit/1041e3e804ae2bb8734b48d07682102e346258d4))

## [0.8.1](https://github.com/jrjohn/arcana-arch-qube/compare/v0.8.0...v0.8.1) (2026-12-27)


### Bug Fixes

* ignore addresses that only name a format, and count only effects the view can receive ([#58](https://github.com/jrjohn/arcana-arch-qube/issues/58)) ([2e5435a](https://github.com/jrjohn/arcana-arch-qube/commit/2e5435a495da17c9271638807d229faad31b3d85))

## [0.8.0](https://github.com/jrjohn/arcana-arch-qube/compare/v0.7.7...v0.8.0) (2026-12-27)


### Features

* judge the six AI-only rules statically and separate gaps from not-applicable rules ([#56](https://github.com/jrjohn/arcana-arch-qube/issues/56)) ([fc141d1](https://github.com/jrjohn/arcana-arch-qube/commit/fc141d1f776edf54967a0097c0ddba855b1af070))

## [0.7.7](https://github.com/jrjohn/arcana-arch-qube/compare/v0.7.6...v0.7.7) (2026-12-21)


### Bug Fixes

* **readme-claims:** Android 測試 source set（androidTest/testDebug/testFixtures）算測試 ([#53](https://github.com/jrjohn/arcana-arch-qube/issues/53)) ([b2d8b11](https://github.com/jrjohn/arcana-arch-qube/commit/b2d8b1155aa387b59799ee41879dbabc6900cb71))

## [0.7.6](https://github.com/jrjohn/arcana-arch-qube/compare/v0.7.5...v0.7.6) (2026-12-21)


### Bug Fixes

* **readme-claims:** 缺 docs/readme-claims.yaml 真的判失敗(critical) ([#51](https://github.com/jrjohn/arcana-arch-qube/issues/51)) ([07076af](https://github.com/jrjohn/arcana-arch-qube/commit/07076af9b6cdaba6660ad435673d402e8beeed56))

## [0.7.5](https://github.com/jrjohn/arcana-arch-qube/compare/v0.7.4...v0.7.5) (2026-12-21)


### Bug Fixes

* **import-graph:** 規則 03 跳過測試來源集(src/test、androidTest、*Tests) ([#49](https://github.com/jrjohn/arcana-arch-qube/issues/49)) ([3942972](https://github.com/jrjohn/arcana-arch-qube/commit/3942972fffaa6cfd0b7a98fbc63490fc714cfc76))

## [0.7.4](https://github.com/jrjohn/arcana-arch-qube/compare/v0.7.3...v0.7.4) (2026-12-21)


### Bug Fixes

* **navgraph:** 沒有 View / Activity 的核心函式庫不套用導覽規則 ([#47](https://github.com/jrjohn/arcana-arch-qube/issues/47)) ([48176f9](https://github.com/jrjohn/arcana-arch-qube/commit/48176f90a8b9a248c3c0a5a10bc865d69071f549))

## [0.7.3](https://github.com/jrjohn/arcana-arch-qube/compare/v0.7.2...v0.7.3) (2026-12-15)


### Bug Fixes

* **readme-claims:** Rust 路徑、impl 方法、檔案與「檔案::測試」寫法不再全判找不到 ([#43](https://github.com/jrjohn/arcana-arch-qube/issues/43)) ([e05eb1d](https://github.com/jrjohn/arcana-arch-qube/commit/e05eb1d8faa893ccead8148544b5865bb6e1d87e))

## [0.7.2](https://github.com/jrjohn/arcana-arch-qube/compare/v0.7.1...v0.7.2) (2026-12-10)


### Bug Fixes

* **readme-claims:** Xcode 測試資料夾 &lt;Target&gt;Tests/ 也算測試檔 ([#39](https://github.com/jrjohn/arcana-arch-qube/issues/39)) ([66b990a](https://github.com/jrjohn/arcana-arch-qube/commit/66b990a64f9ee089a446506ca295009e96fdfdeb))

## [0.7.1](https://github.com/jrjohn/arcana-arch-qube/compare/v0.7.0...v0.7.1) (2026-12-10)


### Bug Fixes

* **rule-03:** Rust 同一個 Impl 拆在多個檔案不再誤判為引用其他 Impl ([#40](https://github.com/jrjohn/arcana-arch-qube/issues/40)) ([ce42d9c](https://github.com/jrjohn/arcana-arch-qube/commit/ce42d9c94d960097f8d05591837e9ea8ea50b019))

## [0.7.0](https://github.com/jrjohn/arcana-arch-qube/compare/v0.6.0...v0.7.0) (2026-12-09)


### Features

* **rules:** README 承諾閘 ([#23](https://github.com/jrjohn/arcana-arch-qube/issues/23) readme-claims) —— README 列的功能必須有接上、有測試 ([#36](https://github.com/jrjohn/arcana-arch-qube/issues/36)) ([a354dc7](https://github.com/jrjohn/arcana-arch-qube/commit/a354dc7bc899455fd8112490d1debefe24253ed2))

## [0.6.0](https://github.com/jrjohn/arcana-arch-qube/compare/v0.5.8...v0.6.0) (2026-12-09)


### Features

* **import-graph:** 用 tree-sitter 語法樹解析 import,取代逐行 regex ([#35](https://github.com/jrjohn/arcana-arch-qube/issues/35)) ([f79cd9a](https://github.com/jrjohn/arcana-arch-qube/commit/f79cd9aa62f5edf54d545d534ebfa0d2ebf4b9a4))

## [0.5.8](https://github.com/jrjohn/arcana-arch-qube/compare/v0.5.7...v0.5.8) (2026-12-09)


### Bug Fixes

* **scoring:** 合規率分母改為規則實際檢查的檔案、AI 合併遵守 scoring_method、模型可設定且快取含模型與 prompt ([#33](https://github.com/jrjohn/arcana-arch-qube/issues/33)) ([eefa071](https://github.com/jrjohn/arcana-arch-qube/commit/eefa07193af72e503e731c26eb0489173a0406ed))

## [0.5.7](https://github.com/jrjohn/arcana-arch-qube/compare/v0.5.6...v0.5.7) (2026-11-25)


### Bug Fixes

* rule03 DI 範圍收斂到組裝根、--ci 失敗印原因、--version 真實版本 ([#30](https://github.com/jrjohn/arcana-arch-qube/issues/30)) ([5ba1fde](https://github.com/jrjohn/arcana-arch-qube/commit/5ba1fdebaf9362a8918e83733bcd47e85ad74243))

## [0.5.6](https://github.com/jrjohn/arcana-arch-qube/compare/v0.5.5...v0.5.6) (2026-11-24)


### Bug Fixes

* **rule03:** esp32 DI 容器只剩組裝根,Impl 只准引自己的標頭 ([#27](https://github.com/jrjohn/arcana-arch-qube/issues/27)) ([218508b](https://github.com/jrjohn/arcana-arch-qube/commit/218508b15f01a2b8570dc5b56b9387ce2baae6df))

## [0.5.5](https://github.com/jrjohn/arcana-arch-qube/compare/v0.5.4...v0.5.5) (2026-11-24)


### Bug Fixes

* **client:** 扁平的 web/mobile/desktop 專案判未分層,不再白送分數 ([#23](https://github.com/jrjohn/arcana-arch-qube/issues/23)) ([b6cb222](https://github.com/jrjohn/arcana-arch-qube/commit/b6cb22240bbe1befdb3ba3385d0a804e710f148a))
* **profiles:** 層靠角色後綴辨識,不靠範本的 arcana- 字面名稱 ([#24](https://github.com/jrjohn/arcana-arch-qube/issues/24)) ([d9b90aa](https://github.com/jrjohn/arcana-arch-qube/commit/d9b90aaf9a29d93c57dd093fd412ae23bf0f7ddf))

## [0.5.4](https://github.com/jrjohn/arcana-arch-qube/compare/v0.5.3...v0.5.4) (2026-11-23)


### Bug Fixes

* **esp32:** 掃 .c 檔,扁平韌體判未分層而不是白送分數 ([#21](https://github.com/jrjohn/arcana-arch-qube/issues/21)) ([0de3ebf](https://github.com/jrjohn/arcana-arch-qube/commit/0de3ebff27d29daa6113d98cf6e09d86d8334e41))

## [0.5.3](https://github.com/jrjohn/arcana-arch-qube/compare/v0.5.2...v0.5.3) (2026-11-22)


### Bug Fixes

* **rust:** import 解析真的開起來 + arch-qube.yaml layer_paths ([#18](https://github.com/jrjohn/arcana-arch-qube/issues/18)) ([ecb453d](https://github.com/jrjohn/arcana-arch-qube/commit/ecb453da74df2ce429931550e58baad27aa118a2))

## [0.5.2](https://github.com/jrjohn/arcana-arch-qube/compare/v0.5.1...v0.5.2) (2026-11-16)


### Bug Fixes

* **rule-16:** 用內容判斷 HTTP handler 是否在 controller 層(handlers_in_controller) ([#16](https://github.com/jrjohn/arcana-arch-qube/issues/16)) ([9c849db](https://github.com/jrjohn/arcana-arch-qube/commit/9c849dba8a7d94dec7cced2614eed70f1832a008))

## [0.5.1](https://github.com/jrjohn/arcana-arch-qube/compare/v0.5.0...v0.5.1) (2026-11-16)


### Bug Fixes

* fail unlayered backends instead of a free 100, require DB evidence for bare .execute/.query ([#14](https://github.com/jrjohn/arcana-arch-qube/issues/14)) ([405a91a](https://github.com/jrjohn/arcana-arch-qube/commit/405a91a20ea20d20c73e092652cf5ce92abe27e5))

## [0.5.0](https://github.com/jrjohn/arcana-arch-qube/compare/v0.4.1...v0.5.0) (2026-10-16)


### Features

* rust-desktop profile ([#12](https://github.com/jrjohn/arcana-arch-qube/issues/12)) ([17a7a0f](https://github.com/jrjohn/arcana-arch-qube/commit/17a7a0fef2e9330e42f4fbd6db856f4d7fdea095))

## [0.4.1](https://github.com/jrjohn/arcana-arch-qube/compare/v0.4.0...v0.4.1) (2026-10-13)


### Bug Fixes

* **deps:** update python docker tag to v3.15 ([#10](https://github.com/jrjohn/arcana-arch-qube/issues/10)) ([f47475e](https://github.com/jrjohn/arcana-arch-qube/commit/f47475e44c9cb5da5d3726a1946ad2a72da7229d))

## [0.4.0](https://github.com/jrjohn/arcana-arch-qube/compare/v0.3.0...v0.4.0) (2026-10-02)


### Features

* dependency inversion support + module boundary rule (Fowler) ([#8](https://github.com/jrjohn/arcana-arch-qube/issues/8)) ([f7cecd7](https://github.com/jrjohn/arcana-arch-qube/commit/f7cecd7b2c9f0377720d4322494c02ea2a5812f1))

## [0.3.0](https://github.com/jrjohn/arcana-arch-qube/compare/v0.2.0...v0.3.0) (2026-10-02)


### Features

* honest scoring + implement the 7 rule checks the scanner skipped ([#6](https://github.com/jrjohn/arcana-arch-qube/issues/6)) ([013fc1e](https://github.com/jrjohn/arcana-arch-qube/commit/013fc1e88503d280075aee880a90626c20117427))

## [0.2.0](https://github.com/jrjohn/arcana-arch-qube/compare/v0.1.1...v0.2.0) (2026-10-02)


### Features

* Architecture Qube MVP — AI-powered Architecture Quality Gate ([73ef324](https://github.com/jrjohn/arcana-arch-qube/commit/73ef324a278bd401f96805c6a7cdae7cc62ec611))
* Phase 2 — full 21 rules + 14 profiles + SonarQube/JUnit/Badge reporters ([97432f6](https://github.com/jrjohn/arcana-arch-qube/commit/97432f6aa9b2e6004e85918232a01f71d1abb5bc))
* Phase 3 — Claude AI semantic analysis engine ([f1d6e83](https://github.com/jrjohn/arcana-arch-qube/commit/f1d6e83026c4d2043bae8c7a6e8898c773b9f1b2))
* Phase 4 — README, init command, pre-commit hook, profile update ([d64ff33](https://github.com/jrjohn/arcana-arch-qube/commit/d64ff331adb9f9523f2aa60c46e528dc02c99563))


### Bug Fixes

* Android data/worker + data/analytics added to DI whitelist ([e764342](https://github.com/jrjohn/arcana-arch-qube/commit/e764342f9bc624921ed0bcdec030914a27f40fc8))
* basename ** wildcard bug + improved DI pattern matching ([2268617](https://github.com/jrjohn/arcana-arch-qube/commit/2268617d253530f1ca99ccde708b5349182fab6d))
* Docker path resolution for rules/profiles directories ([40452d7](https://github.com/jrjohn/arcana-arch-qube/commit/40452d7e8bd757dbb2f26206eedd12a03c4a1deb))
* eliminate ~85% false positives in architecture scanning ([f88acf8](https://github.com/jrjohn/arcana-arch-qube/commit/f88acf838d2cc63a796795eefcbb401b56392c88))
* eliminate remaining false positives — fnmatch→PurePath, DI patterns ([121a549](https://github.com/jrjohn/arcana-arch-qube/commit/121a549a41627eb6ce5dad1bcbebeeba20f664d3))
* exclude mod.rs and __init__.py from impl-naming check ([99489fd](https://github.com/jrjohn/arcana-arch-qube/commit/99489fd0185141761caba4bc0f43e9264b43f1cf))
* exclude test/spec files from impl-import-restriction rule ([53bb42a](https://github.com/jrjohn/arcana-arch-qube/commit/53bb42a19eb04fb5f49e1d7b12289d40a1988185))
* **go profile:** put domain layer first to avoid domain/repository/ misclassification ([ec6ebe0](https://github.com/jrjohn/arcana-arch-qube/commit/ec6ebe0f395d2d0061f3a27e27dab03b50448440))
* **packaging:** bundle profile + rules YAMLs in pip package ([1e9c7ab](https://github.com/jrjohn/arcana-arch-qube/commit/1e9c7abdcb13eb3635f4c2030979a17e000dfa8f))
* **python profile:** add adapters/tasks/decorators/routes as DI container files ([29030b0](https://github.com/jrjohn/arcana-arch-qube/commit/29030b0b645636a8af133d081b4878abd19d4b4f))
* Rust workspace crate layer paths + HarmonyOS impl colocation ([ce45699](https://github.com/jrjohn/arcana-arch-qube/commit/ce45699b600f4dd6fa9bf11401c7532f1a83d818))
* **stm32:** correct source_roots to Targets/*/Main + register AppContainer.cpp as DI container ([aba46c8](https://github.com/jrjohn/arcana-arch-qube/commit/aba46c82403589b52055c16af11bf5441d0e52a6))
