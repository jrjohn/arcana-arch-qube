# AGENTS.md — arcana-arch-qube

Instructions for any AI coding agent (Claude Code, Codex, Cursor, Copilot, Gemini…) working in this
repository. `CLAUDE.md` points here; this file is the single source.

> **You MUST NOT report a task as done until `python -m pytest` exits 0.** The suite scans this
> repository with its own rules (`tests/test_this_repository.py`), so broken layering, an unwired
> README claim or a wrong rule count fails it. There is no CI test job: a push to `main` can release
> and publish the Docker image that other repositories' pipelines pull, so nothing else catches it.

## 0. First commands in a fresh clone

```bash
python -m venv .venv && . .venv/bin/activate   # Python 3.10 or newer to run the tool, 3.11 for the tests
pip install -e '.[dev]'
python -m pytest
```

## 1. Adding something

| You want | Do this | Never do this |
|---|---|---|
| A rule using an existing check | a YAML file in `src/arch_qube/rules/{common,client,backend}/` | code |
| A new check | a `Check` in the `checks()` of one of the providers in `src/arch_qube/services/impl/*_check_provider_impl.py`, then a rule that names it | never pass when the check cannot tell: return `Declined(reason)` (NOT EVALUATED). `not_applicable=True` only with evidence from the project's files, stated in the reason |
| A pattern or word list a rule searches for | `params:` of the rule, or `src/arch_qube/config/check_defaults.yaml` when custom rule files must get it too | a constant in the scanner |
| A framework | `src/arch_qube/profiles/<name>.yaml`, and the list in `controllers/init_controller.py` | framework names in Python checks |
| A report format | `mappers/reports/<x>_report.py` with `render_<x>(ReportDto) -> str`, one line in `services/impl/report_service_impl.py` | formatting in a controller |
| Any of these | update the README's tables and `docs/readme-claims.yaml` | a README line without a test that fails when it stops being true |

## 2. Layers — where a file goes

All paths are under `src/arch_qube/`.

| Layer | Path | Contains | May depend on |
|---|---|---|---|
| Entry + DI | `cli.py` (click group), `__main__.py`, `di_container.py` | command registration; `DIContainer`, one lazy property per object | everything; `di_container.py` is the only place that names `*Impl` classes |
| Boundary | `controllers/` | `scan_controller.py`, `init_controller.py`: options → request DTO → service → exit code. `scan_view.py`, `ci_summary.py`: console text drawn from DTOs | service interfaces (via `di_container.container`), dto, mappers, domain |
| Service | interface `services/<x>_service.py` (ABC); impl `services/impl/<x>_service_impl.py` | `quality_gate` (the whole scan), `static_scan` (runs rules), `import_graph`, `readme_claims`, `ai_review`, `scoring`, `report`, `profile`, `project_init` | repository interfaces, other service interfaces, dto, mappers, domain, core |
| Checks | `services/check_provider.py` (ABC), `services/impl/*_check_provider_impl.py`; `services/scan_context.py` | one provider per kind of evidence: import graph, file structure, content | as services |
| Analysis functions | `services/checks/`, `services/parsing/` | functions from text to findings or imports; they open no file | domain, core |
| Evidence | `services/evidence/` | functions that look through the project for what a rule is about (view models, entities, screens, a client's repositories) or prove there is none | `scan_context`, analysis functions, domain, core |
| Repository | interface `repositories/<x>_repository.py`; impl `repositories/impl/<x>_repository_impl.py` | rules, profiles, project sources, README claims, AI verdicts and their cache, reports, the project `init` sets up | DAO interfaces, mappers, domain, core |
| DAO | interface `dao/<x>_dao.py`; impl `dao/impl/<x>_dao_impl.py` | the only code that opens files, parses YAML files, runs git or calls the Claude client | nothing above |
| DTO | `dto/` | requests, plans, outcomes, the report in plain values | domain |
| Mappers | `mappers/` | YAML / XML / JSON / options → model, model → DTO, DTO → report text | dto, domain |
| Domain | `domain/` | rules, profiles and path classification, import graph, compliance formula, claims | domain |
| Core | `core/` | text helpers shared by several layers: which files are tests, Rust test blocks | nothing |
| Rule data | `rules/**/*.yaml`, `profiles/*.yaml`, `config/check_defaults.yaml` | shipped as package data (`pyproject.toml`) | — |
| Python API | `scanner.py`, `rules/loader.py`, `rules/models.py`, `profiles/loader.py`, `scoring/engine.py` | import paths kept for callers; each forwards to the container or re-exports the domain | the container |

Direction is one way: controller → service → repository → DAO. Worked example of every layer:
`arch-qube scan` → `scan_controller.py` → `QualityGateService` → `StaticScanService` →
`SourceRepository` → `FileDao`, wired in `di_container.py`.

## 3. Rules

| # | Rule | Enforced by |
|---|---|---|
| R1 | Services, repositories and DAOs are ABCs implemented by `X…Impl` in the `impl/` directory beside them, file `x_…_impl.py`, dependencies passed to `__init__`. | own gate: "Interface/Impl Colocation", "Implementation Naming Convention" |
| R2 | Only `di_container.py` names a concrete `*Impl` class. Tests replace a dependency by assigning it on a fresh `DIContainer()`. | own gate: "Only DI Container Imports Impl" |
| R3 | Controllers call services only, services call repositories only, only DAOs do I/O. | own gate: "Layer Direction Enforcement", "Backend Layer Chain"; the I/O half is on you |
| R4 | A controller function is at most 20 lines, signature included. | own gate: "No Business Logic in Boundary" |
| R5 | **A change must not alter what the tool reports for other repositories unless that is its purpose.** Pipelines pin a version and compare scores. Scan real repositories before and after, and explain each difference in the pull request. | on you |
| R6 | A check never turns "could not look" into "no violations": an unknown check, an empty scope or a missing layer is NOT EVALUATED. | `tests/test_honest_scoring.py` |
| R7 | Fix a wrong rule in its own commit, with one test where it must report and one where it must not. Never lower a threshold, weaken a pattern or add an exclusion to pass. | on you |
| R8 | CLI options, exit codes (0 pass, 1 fail, 2 setup error), report file names and JSON keys are a public contract. | `tests/test_cli_commands.py`, `tests/test_reports.py` |

## 4. The gate on this repository

`arch-qube scan . --framework python --no-ai` from the repository root: the root, not `src`, or
`tests/`, `README.md` and `docs/readme-claims.yaml` are not seen. Read every FAIL row and
`files_checked`, not only the score; "NOT EVALUATED" is not a pass.

To verify that the tests behind the README claims also ran and passed:

```bash
python -m pytest --junitxml=junit.xml
arch-qube scan . --framework python --no-ai --junit junit.xml
```

## 5. Before you say "done"

```bash
python -m pytest --cov=arch_qube       # must exit 0; keep new code at 80 % or more
arch-qube scan . --framework python --no-ai --ci   # must print nothing and exit 0
```

Commits follow Conventional Commits: release-please turns `feat:` and `fix:` on `main` into a release.

## 6. Reference

- README claims ledger: `docs/readme-claims.md`.
- History of the import parser: `docs/tree-sitter-migration.md` (a proposal; import parsing has since
  moved to tree-sitter, the content checks have not).
