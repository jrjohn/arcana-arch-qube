<p align="center">
  <img src=".github/badges/architecture-qube-ai-powered-gold-f05748ed.svg" alt="Architecture Qube">
  <img src=".github/badges/rules-23-blue.svg" alt="Rules">
  <img src=".github/badges/profiles-15-blue.svg" alt="Profiles">
  <img src=".github/badges/license-mit-green-544c7119.svg" alt="License">
</p>

<h1 align="center">Architecture Qube</h1>

<p align="center">
  <strong>AI-powered Architecture Quality Gate for CI/CD</strong><br>
  Detect layering, Clean Architecture and MVVM violations automatically.
</p>

<p align="center">
  <a href="#quick-start">Quick Start</a> &bull;
  <a href="#features">Features</a> &bull;
  <a href="#rules">Rules</a> &bull;
  <a href="#profiles">Profiles</a> &bull;
  <a href="#ci-integration">CI Integration</a> &bull;
  <a href="#ai-analysis">AI Analysis</a>
</p>

---

## Quick Start

```bash
pip install -e .

# Static scan only (no API key, no network)
arch-qube scan . --framework angular --no-ai

# Static scan + AI semantic analysis
arch-qube scan . --framework springboot --api-key $ANTHROPIC_API_KEY

# CI: silent when it passes, says why when it fails
arch-qube scan . --framework react --no-ai --ci
```

Scan the **repository root**, not `./src`: the source directory is found from the profile, and the
test-suite and README-claims rules need `tests/`, `README.md` and `docs/readme-claims.yaml`. A project
without `docs/readme-claims.yaml` fails ([docs/readme-claims.md](docs/readme-claims.md)).

### Example Output

```
                      Architecture Qube Results
┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━┳━━━━━━━━━━━━┳━━━━━━━━┓
┃ Rule                             ┃ Severity ┃ Compliance ┃ Status ┃
┡━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━╇━━━━━━━━━━━━╇━━━━━━━━┩
│ Layer Direction Enforcement      │ critical │       100% │  PASS  │
│ Only DI Container Imports Impl   │ critical │       100% │  PASS  │
│ MVVM I/O/E Structure             │ critical │       100% │  PASS  │
│ Backend Layer Chain              │ critical │       100% │  PASS  │
│ Interface/Impl Colocation        │  major   │       100% │  PASS  │
│ Implementation Naming Convention │  minor   │       100% │  PASS  │
└──────────────────────────────────┴──────────┴────────────┴────────┘

PASS — 100.0/100 (A+)
```

---

## Features

Each line below is a claim checked by this tool's own `readme-claims` rule: see
[docs/readme-claims.yaml](docs/readme-claims.yaml) for the code and the tests behind it.

- **23 rules** in YAML (common, client, backend, module boundary, README claims), each with a static check
- **15 framework profiles**: which directory is which layer, and what each layer may import
- **Import graph from syntax trees** (tree-sitter), so comments, strings and multi-line imports are read correctly
- **Reported regex fallback** when a grammar cannot load, never a silent one
- **Layer direction** check: no upward and no layer-skipping imports
- **Only the DI container names an implementation** (`*Impl`)
- **No database access in the service layer**; in a project without layers, none outside a repository
- **HTTP handlers outside the controller layer** are found by their signature (Rust/axum only)
- **Boundary methods stay small**: by length, or by business logic for immediate-mode UI
- **Module boundaries**: a module is used only through its public files
- **README claims gate**: every listed feature must be wired and tested, and with `--junit` its tests must have passed
- **Honest scoring**: a rule that looked at nothing is reported as not evaluated, not as 100%
- **Not applicable needs evidence**: the report names what was looked for and not found, apart from the rules that were not evaluated
- **Fail on gaps** (`--fail-on-not-evaluated`): a rule nobody could judge fails the scan
- **View model checks**: input, output and effect segments, and no state the view can write to outside `models`
- **Offline checks**: the four cache tiers a repository reaches, and the parts of offline-first that are in use
- **Security checks**: defects visible in the text (TLS verification off, clear-text hosts, open CORS with credentials, …), with a list of what was not checked
- **Handler contracts**: handlers name DTOs, never an Entity
- **Unlayered projects fail** instead of passing every layer rule for free
- **Project layers** in the project's own `arch-qube.yaml` (`layer_paths`, `dip_ports`)
- **AI semantic review** with Claude for rules that patterns cannot check, cached by model + prompt
- **Changed files only** (`--diff-only`) for the AI review; [see its limit](#ai-analysis)
- **Five report formats**: JSON, Markdown, SonarQube Generic Issue Import, JUnit XML, shields.io badge
- **CI mode** (`--ci`): silent on pass; on failure prints each violated rule with file and line
- **`arch-qube init`** writes a config file, updates `.gitignore` and can install a pre-commit hook
- **Custom rules and profiles** from your own directories (`--rules`, `--profiles`)

## How It Works

```
arch-qube scan . --framework angular --ci
        │
        ├── Stage 1: Static scanner — no network
        │   ├── Import graph (tree-sitter)  → layer direction violations
        │   ├── File structure → impl/ colocation
        │   ├── Naming → *Impl convention
        │   └── Annotations → @Transactional placement
        │
        ├── Stage 2: AI Analyzer (Claude API; only with an API key)
        │   ├── Semantic analysis (business logic in boundary?)
        │   ├── MVVM I/O/E pattern compliance
        │   ├── Cache strategy verification (client)
        │   └── Results cached by model + prompt hash
        │
        └── Output
            ├── JSON report
            ├── Markdown summary
            ├── SonarQube Generic Issue Import
            ├── JUnit XML (Jenkins)
            └── Badge (shields.io)
```

---

### Import parsing (tree-sitter)

The import graph is built from real syntax trees (tree-sitter, grammars pinned in
`pyproject.toml`), so a commented-out import, an import written inside a string/docstring, or an
import split over several lines (`import {\n A,\n} from`, `use a::{b, c::d}`, Go `import ( ... )`,
Java `import a.b.*;`, indented Python imports) is read the way the compiler reads it.

| Extensions | Parser |
|---|---|
| `.rs` `.py` `.ts` `.tsx` `.js` `.kt` `.java` `.swift` `.go` `.c` `.cpp/.hpp/.h` `.cs` | tree-sitter, own grammar |
| `.ets` (ArkTS) | tree-sitter **TypeScript** grammar (no ArkTS grammar is published; imports are plain TS) |
| `.vue` | tree-sitter TypeScript on the `<script>` blocks |

`index.ts` re-exporting its own sub-module (`export * from './impl/x'`) is module structure, not
a dependency (same as Rust `pub use child::X`). If a grammar cannot load, that language falls back
to the old line regex and the report says so (`meta.import_parsers` in JSON, a line in Markdown and
on the console; `--ci` prints fallbacks to stderr). `ARCH_QUBE_NO_TREE_SITTER=all|<grammar>,...`
forces the fallback.

## Rules

### Common (All Platforms)

| # | Rule | Severity | Weight | Check |
|---|------|----------|--------|-------|
| 1 | Layer Direction | Critical | 15 | Static |
| 2 | Interface/Impl Colocation | Major | 5 | Static |
| 3 | Impl Import Restriction | Critical | 8 | Static |
| 4 | Impl Naming Convention | Minor | 3 | Static |
| 5 | DTO/Entity Separation | Major | 7 | Static+AI |
| 6 | No Business Logic in Boundary | Major | 8 | Static+AI |
| 7 | Defense-in-Depth Security | Critical | 5 | Static+AI |
| 8 | Test suite exists (coverage itself is **not** measured) | Major | 5 | Static |

### Client (Web + Mobile + Desktop)

| # | Rule | Severity | Weight | Check |
|---|------|----------|--------|-------|
| 9 | MVVM I/O/E Structure | Critical | 3 | Static+AI |
| 10 | MVVM I/O/E Models | Major | 3 | Static+AI |
| 11 | Unidirectional Data Flow | Critical | 3 | Static+AI |
| 12 | View Cannot Call Service | Critical | 3 | Static |
| 13 | 4-Layer Progressive Cache | Major | 3 | Static+AI |
| 14 | Type-Safe NavGraph | Major | 3 | Static+AI |
| 15 | Offline-First Design | Major | 3 | Static+AI |

### Backend (Cloud Services)

| # | Rule | Severity | Weight | Check |
|---|------|----------|--------|-------|
| 16 | Controller->Service->Repo->DAO | Critical | 5 | Static |
| 17 | Service Cannot Access DB | Critical | 5 | Static |
| 18 | Controller Cannot Use DAO | Critical | 4 | Static |
| 19 | Transaction at Service Only | Critical | 4 | Static |
| 20 | Controller Uses DTO | Major | 3 | Static+AI |
| 21 | Repository Cannot Call Service | Critical | 2 | Static |

### Modules and README (All Platforms)

| # | Rule | Severity | Weight | Check |
|---|------|----------|--------|-------|
| 22 | Module Boundary (public API only) | Major | 5 | Static |
| 23 | README Claims Are Implemented | Critical | 10 | Static |

"Static+AI" rules are judged by their static check alone unless the AI stage runs.

### What the static checks cannot tell

A static pass is weaker than a review. For rules 7, 9, 10, 13, 15 and 20 the scan settles this much:

| # | Checked | Not checked |
|---|---------|-------------|
| 7 | Defects visible in the text; for servers, that authentication and input validation exist at all | Whether every endpoint uses them, injection, secrets, configuration files. The report lists both |
| 9 | Each ViewModel (or a file next to it that shares its name) declares inputs, outputs and effects. A `Channel`, `SharedFlow` or `Subject` counts as an effect only if the view can receive from it | Whether the segments are used (a public `Effect` type counts even if nothing emits it), or whether a ViewModel without side effects needs an effect |
| 10 | Mutable state exposed outside `models` in Kotlin, Swift, C#, TypeScript and Vue | ArkTS, C++ and Rust: **not evaluated**, as is any ViewModel whose state is not recognised (listed) |
| 13 | A repository reaches a memory cache, an LRU cache, a local database and an API. One LRU cache is enough unless the README promises a memory cache in front of it | The order they are read in, expiry, invalidation |
| 15 | Queue, network state, sync on reconnect and local storage exist and are in use | Whether a queued change survives a restart and arrives; conflicts |
| 20 | Handler signatures, bound bodies and JSON arguments that name an Entity | Entities returned through a variable without a type; handler files that name neither are listed |

### Not evaluated and not applicable

- **NOT EVALUATED** — the rule has something to judge, or may have, and the scan could not. It does not
  count in the score, so it is printed first, also on a passing `--ci` run. With
  `--fail-on-not-evaluated` it fails the scan; by default it does not.
- **Not applicable** — the project shows that there is nothing to judge, and the report says how: no
  UI file and no UI toolkit in a server, no network code in an app. Choosing a backend profile for
  a project that has screens does not make the client rules inapplicable.

**Add a rule = add a YAML file.** A new check name also needs code: a handler in one of the
`CheckProvider`s under `src/arch_qube/services/impl/` (see [AGENTS.md](AGENTS.md)).

> **About "AST":** `ast_checks:` in rule YAML and `check_type: "ast"` in reports are historical names
> for *static* checks. Imports do come from syntax trees; the other static checks are file-layout and
> line patterns, so macros, conditional compilation and unusual formatting can be missed. The
> console and the JSON `static_analysis` field still describe imports as regex-parsed, which has
> been out of date since tree-sitter was added; `import_parsers` says what really read each file type.

### Scoring

- A rule's compliance = files without a violation / **files that rule actually checked**
  (`files_checked` in the JSON report) — not every file in the project. A service-only rule with
  1 bad service out of 5 scores 80%, however many other files the project has.
- A rule whose checks looked at zero files is **NOT EVALUATED** (or not applicable, with evidence) and excluded from the score.
- `scoring.method: boolean` rules are all or nothing (any violation = 0%), including when the
  violation comes from the AI stage.
- Score = weighted average over evaluated rules; any critical violation fails the gate.

---

## Profiles

15 framework profiles with platform-specific layer definitions. The name in `code` is the value for
`--framework`:

| Platform | Frameworks |
|----------|-----------|
| **Web** | Angular `angular`, React `react`, Vue `vue` |
| **Mobile** | iOS (SwiftUI) `ios`, Android (Compose) `android`, HarmonyOS (ArkUI) `harmonyos` |
| **Desktop** | Windows (WinUI 3) `windows`, Rust (egui) `rust-desktop` |
| **Backend** | Spring Boot `springboot`, Python/Flask `python`, Go `go`, Rust `rust`, Node.js `nodejs` |
| **Embedded** | STM32 `stm32`, ESP32 `esp32` |

`arch-qube init` offers all of them except `rust-desktop`.

Each profile defines: layer paths, allowed dependencies, import patterns, file extensions, DI container files, naming conventions.

C and C++ includes name a header without its directory; they are looked up among the project's files, so the layer rules see them. A name that files of different layers share stays open.

---

## CI Integration

### Jenkins Pipeline

```groovy
stage('Architecture Qube') {
    steps {
        sh '''
            arch-qube scan . \
                --framework ${FRAMEWORK} \
                --no-ai --ci \
                --format json,markdown,sonar,junit
        '''
    }
    post {
        always {
            junit 'arch-qube-reports/arch-qube-junit.xml'
            archiveArtifacts 'arch-qube-reports/**'
        }
    }
}
```

### SonarQube Integration

```properties
# sonar-project.properties
sonar.externalIssuesReportPaths=arch-qube-reports/arch-qube-sonar.json
```

### Pre-commit Hook

```bash
#!/bin/sh
# .git/hooks/pre-commit
arch-qube scan . --framework angular --no-ai --ci
```

### GitHub Actions

```yaml
- name: Architecture Qube
  run: arch-qube scan . -f react --ci
  env:
    ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
```

---

## AI Analysis

Stage 2 uses Claude API for what the static checks can only approximate:

- **Business logic in Controller** — is this `if/else` domain logic or routing?
- **MVVM I/O/E compliance** — does the ViewModel have proper input/output/effect segments?
- **DTO leakage** — does the Entity leak through the API boundary?
- **Cache strategy** — is the 4-layer cascade implemented? (client profiles)

**Cost control:**
- `--diff-only` reviews only the files changed since `--base-branch`. The static scan always covers the
  whole project. **Limit:** this works when the source root is the repository root. When the profile
  uses a sub-directory such as `src/`, no changed file is recognised and every file is reviewed.
- **Limit:** rules 7, 14 and 15 ask about the project as a whole, but each request carries the path of a
  single file and no content, so treat their AI verdicts as weak.
- Results cached by a hash of model + full prompt (switching model or editing a prompt template invalidates the cache)
- Skip files > 50KB
- Model: `claude-sonnet-5-5` by default; override with `--ai-model` or `ARCH_QUBE_AI_MODEL`

---

## CLI Reference

```
arch-qube scan [PATH] [options]        (default: the current directory)

Options:
  -f, --framework TEXT    Framework profile (required)
  --rules PATH            Rules directory, used instead of the bundled rules
  --profiles PATH         Profiles directory, used instead of the bundled profiles
  --threshold FLOAT       Pass/fail score 0-100 (default: 95)
  -o, --output PATH       Output directory (default: arch-qube-reports/)
  --format TEXT           json,markdown,sonar,junit,badge (default: json,markdown)
  --ci                    CI mode: silent on PASS, prints a failure summary on FAIL
  --ci-max-locations N    With --ci: file:line entries listed per violated rule (default: 10)
  --junit PATH            JUnit XML of this CI run: README claims' tests must have passed (repeatable)
  --no-ai                 Skip AI analysis (static scan only)
  --fail-on-not-evaluated Fail when a rule could not be judged (not applicable rules do not count)
  --diff-only             AI review of git-changed files only
  --base-branch TEXT      Base branch for diff (default: main)
  --api-key TEXT          Claude API key (or ANTHROPIC_API_KEY env)
  --ai-model TEXT         Claude model for AI checks (or ARCH_QUBE_AI_MODEL env; default claude-sonnet-5-5)

Exit codes:
  0  PASS (score >= threshold)
  1  FAIL (score < threshold, critical violation, or a gap with --fail-on-not-evaluated)
  2  ERROR (config/setup issue)

arch-qube init --framework NAME [--hook]
```

---

## Scoring

```
Score = Sum(rule_weight * compliance%) / total_weight * 100

A+: 98-100    A: 95-97    B: 85-94    C: 70-84    D: 50-69    F: 0-49
```

Any **critical** rule failure = automatic FAIL regardless of score.

---

## Development

```bash
pip install -e '.[dev]'
python -m pytest                              # includes a scan of this repository by itself
arch-qube scan . --framework python --no-ai   # the same scan, with the report
```

The code follows the layers the tool enforces: [AGENTS.md](AGENTS.md) says what goes where.

---

## Adding Custom Rules

```yaml
# my-rules/my-rule.yaml — run with: arch-qube scan . -f <framework> --rules my-rules/
# The directory replaces the bundled rules: copy the ones you want to keep into it.
# prompt_template is a format string: write literal braces twice.
id: my-custom-rule
name: "My Custom Architecture Rule"
category: common
severity: major
weight: 5

ast_checks:
  - type: import_direction
    check: "no_upward_imports"

ai_checks:
  - type: semantic_review
    prompt_template: |
      Check this file for my custom pattern...
      {file_content}
      Respond JSON: {{"compliant": true/false, "violations": [...]}}

scoring:
  method: percentage
  pass_threshold: 100
```

---

## License

MIT (declared in `pyproject.toml`).

---

<p align="center">
  <strong>SonarQube manages code quality. Architecture Qube manages architecture quality.</strong>
</p>
