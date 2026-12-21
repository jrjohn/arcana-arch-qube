"""Checks for rules 05, 06, 08, 12, 14, 17, 19.

Until 2026-10-02 these rules declared check names the scanner never implemented, so they scored
100% without reading any code. Each check here is deliberately narrow: three of them guard
critical rules, where one finding fails the whole gate, so a false positive turns a repo's CI red
for no reason. When a heuristic cannot tell, it does not report.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Iterator

from arch_qube.rules.models import CheckType, Violation
from arch_qube.scanners.import_graph import blank_rust_cfg_test

# Boundary = the layer that talks to the outside world.
_BOUNDARY = {"backend": {"controller"}, "client": {"presentation", "view"}}

_COMMENT_PREFIXES = ("//", "#", "*", "/*", "--", "<!--")

_TEST_DIR_NAMES = {"test", "tests", "__tests__", "spec", "specs", "androidtest", "unittest",
                   "integrationtest", "testing"}
_TEST_FILE_RE = re.compile(
    r"(\.spec\.|\.test\.|_test\.(go|py|rs|cpp|c)$|^test_.*\.py$|Tests?\.(java|kt|swift|cs)$|"
    r"Test\.(cpp|hpp)$|test_.*\.(cpp|c)$)")
_SKIP_DIRS = {".git", "node_modules", "build", "dist", "target", ".gradle", ".build", "out",
              "coverage", ".scannerwork", "arch-qube-reports", "DerivedData", "Pods", "vendor"}


_GRADLE_TEST_SET = re.compile(r"(?:androidTest|test|testFixtures)(?:[A-Z]\w*)?")


def _is_test_path(rel: str) -> bool:
    """Test code, which no content rule judges. The leading "/" makes a top-level tests/ count
    (crates/x/tests/ did, tests/ at the scan root did not); Rust test modules are files named
    tests.rs or *_tests.rs (`#[cfg(test)] mod tests;`), so they carry no .test. marker."""
    lower = "/" + rel.lower()
    name = lower.rsplit("/", 1)[-1]
    # Xcode / Swift Package test targets live in a folder named <Target>Tests or <Target>UITests
    # (arcana-iosTests/), never tests/ — the same "ends with Tests" rule the layer scan uses.
    xcode_test_dir = any(seg.endswith("Tests") for seg in rel.split("/")[:-1])
    # Gradle / Android source sets: src/androidTest/, src/testDebug/, src/androidTestRelease/,
    # src/testFixtures/ — instrumented device tests never sit under /test/, so they were read as
    # production code (counted as callers, invisible to readme-claims `tests:`).
    parts = rel.split("/")
    gradle_test_set = any(a == "src" and _GRADLE_TEST_SET.fullmatch(b) for a, b in zip(parts, parts[1:-1]))
    return (any(p in lower for p in (".spec.", ".test.", "_test.", "_spec.", "mock", "stub.",
                                     "fixture", "/test/", "/tests/", "/__tests__/"))
            or xcode_test_dir or gradle_test_set
            or name == "tests.rs" or name.endswith("_tests.rs"))


def _layer_files(ctx, layers: set[str], skip_di: bool = True) -> Iterator[tuple[str, list[str]]]:
    """(relative path, lines) for every non-test source file in the given layers.

    skip_di=False for content rules: the rust profile treats every lib.rs/mod.rs as a DI container
    (right for import-direction checks — they re-export), but SQL in a service crate's lib.rs is
    still SQL in the service layer (a planted query there went unseen on 2026-10-02)."""
    for ext in ctx.profile.file_extensions:
        for fpath in ctx.profile.source_files(ctx.source_root, ext):
            rel = str(fpath.relative_to(ctx.source_root))
            if _is_test_path(rel) or (skip_di and ctx.profile.is_wiring_file(rel)):
                continue
            if _content_layer(ctx.profile, rel) not in layers:
                continue
            try:
                lines = fpath.read_text(encoding="utf-8", errors="ignore").splitlines()
            except OSError:
                continue
            if fpath.suffix == ".rs":  # inline `#[cfg(test)] mod tests { ... }` is test code too
                lines = blank_rust_cfg_test(lines)
            yield rel, lines


def _content_layer(profile, rel: str) -> str | None:
    """Layer for content rules. classify_file() returns the FIRST layer whose path appears, and the
    go profile lists the shared `domain` layer first (ec6ebe0, to stop dependency-inversion
    imports from being flagged), so internal/domain/service/x.go classifies as domain and the
    service checks never saw a go service. If the first match is a shared layer, a more specific
    non-shared layer in the same path wins. Import-direction rules keep using classify_file."""
    return profile.classify_specific(rel)


def _code_lines(lines: list[str]) -> Iterator[tuple[int, str]]:
    """(line number, text) for lines that are not comments (line comments and /* */ blocks)."""
    in_block = False
    for i, raw in enumerate(lines, 1):
        s = raw.strip()
        if in_block:
            if "*/" in s:
                in_block = False
            continue
        if s.startswith("/*") and "*/" not in s:
            in_block = True
            continue
        if not s or s.startswith(_COMMENT_PREFIXES) or s.startswith('"""') or s.startswith("'''"):
            continue
        yield i, raw


def _boundary_layers(ctx) -> set[str]:
    names = set(ctx.profile.get_layer_order())
    return _BOUNDARY.get(ctx.profile.category, set()) & names


def _v(file: str, line: int, message: str, suggestion: str) -> Violation:
    return Violation(file=file, line=line, message=message, suggestion=suggestion,
                     check_type=CheckType.AST)


# ---------- 05 dto-entity-separation: boundary must not import Entity classes ----------

# An Entity is something that lives in an entity/ or entities/ package. Matching the class name
# instead flagged Spring's ResponseEntity in every controller (7 of 11 hits in arcana-cloud-springboot).
_ENTITY_TARGET = re.compile(r"(^|/)entit(y|ies)(/|$)", re.I)


def check_boundary_uses_dto(ctx, check) -> list[Violation]:
    boundary = _boundary_layers(ctx)
    out = []
    for e in ctx.edges:
        if e.source_layer not in boundary or ctx.profile.is_wiring_file(e.source_file):
            continue
        if _ENTITY_TARGET.search(e.target_import):
            out.append(_v(e.source_file, e.line,
                          f"Boundary '{e.source_layer}' imports an Entity: '{e.target_import}'",
                          "Expose a DTO and convert with a Mapper; keep Entities behind the service layer."))
    return out


# ---------- 06 no-business-logic-in-boundary: boundary methods stay short ----------

_FUNC_START = {
    ".py": re.compile(r"^(\s*)(async\s+)?def\s+\w+"),
    ".go": re.compile(r"^\s*func\b"),
    ".rs": re.compile(r"^\s*(pub(\([^)]*\))?\s+)?(async\s+)?(unsafe\s+)?fn\s+\w+"),
    ".swift": re.compile(r"^\s*(@\w+\s+)*((public|private|internal|fileprivate|open|override|"
                         r"static|class|mutating|final|nonisolated)\s+)*func\s+\w+"),
    ".kt": re.compile(r"^\s*(@\w+(\([^)]*\))?\s+)*((public|private|internal|protected|override|"
                      r"suspend|inline|open|operator)\s+)*fun\s+"),
    ".java": re.compile(r"^\s*(@\w+(\([^)]*\))?\s+)*(public|private|protected)\s+"
                        r"(static\s+|final\s+|synchronized\s+|abstract\s+)*[\w<>\[\],.? ]+\s+\w+\s*\("),
    ".cs": re.compile(r"^\s*(\[[^\]]*\]\s*)*(public|private|protected|internal)\s+"
                      r"(static\s+|async\s+|override\s+|virtual\s+|sealed\s+)*[\w<>\[\],.? ]+\s+\w+\s*\("),
    ".ts": re.compile(r"^\s*(export\s+)?(default\s+)?(async\s+)?function\s+\w+|"
                      r"^\s*((public|private|protected|static|async|readonly)\s+)*\w+\s*\([^)]*\)\s*"
                      r"(:\s*[^={]+)?\{\s*$"),
}
for _ext in (".tsx", ".js", ".vue", ".ets"):
    _FUNC_START[_ext] = _FUNC_START[".ts"]
_NOT_A_FUNC = re.compile(r"^\s*(if|for|while|switch|catch|else|return|try|do|when|guard)\b")
# Declarative UI is long by nature and is not business logic: ArkUI/SwiftUI/Compose layout blocks
# (Column() { ... }, Row, Scroll — capitalised, they are component calls, not methods) and the render
# entry points. 26 of harmonyos's first-pass hits were `Column`, 12 were `build`.
_UI_RENDER = {"build", "render", "body", "template", "setup", "Content", "View"}


def _is_ui_block(name: str, lines: list[str], idx: int, ext: str) -> bool:
    if name in _UI_RENDER:
        return True
    if ext in (".ts", ".tsx", ".js", ".vue", ".ets") and name[:1].isupper():
        return True
    if ext == ".kt" and any("@Composable" in lines[j] for j in range(max(0, idx - 3), idx + 1)):
        return True
    return False


def _brace_body_len(lines: list[str], start: int) -> int:
    """Lines from `start` (0-based, the header) to the brace that closes the first '{'."""
    depth, opened = 0, False
    for j in range(start, min(len(lines), start + 2000)):
        code = re.sub(r'"(\\.|[^"\\])*"|\'(\\.|[^\'\\])*\'|//.*$', "", lines[j])
        for ch in code:
            if ch == "{":
                depth += 1
                opened = True
            elif ch == "}":
                depth -= 1
                if opened and depth == 0:
                    return j - start + 1
        if not opened and j - start > 3:  # declaration without a body (interface, abstract)
            return 0
    return 0


def _indent_body_len(lines: list[str], start: int, indent: int) -> int:
    end = start + 1
    while end < len(lines):
        s = lines[end]
        if s.strip() and (len(s) - len(s.lstrip())) <= indent:
            break
        end += 1
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    return end - start


# --- rust-desktop (boundary_measure: logic): count business logic, not lines ---
# An egui view function is a tree of ui.* calls and layout closures; 60 lines of that is a form,
# not business logic (same reasoning as the ArkUI Column/Row exemption above). For profiles with
# boundary_measure "logic" a view function is scored by the constructs that ARE business logic,
# one score per code line (the heaviest construct on it), and flagged above max_logic_points:
#
#   3  infra call    a call through a service / repository / dao / plugin host / settings /
#                    sync / unit-of-work handle (`self.svc.x.set(..)`, `repo.find(..)`,
#                    `OrderService::new(..)`) — a View reaches these only through its ViewModel
#   2  mutation      state that outlives the call: compound assignment (`total += ..`), a
#                    collection mutator (insert/remove/pop_*/retain/clear/...) on a field or
#                    parameter, or a field assignment — except on a UI value (a local or parameter
#                    whose type/initialiser is an egui type: `v.panel_fill = ..` on Visuals is
#                    styling). Filling a `let mut` Vec built in the function is output, not state.
#   2  aggregation   a loop whose body neither draws nor emits, or .sum()/.fold()/.product()
#   1  arithmetic    a binary + - * / % on values, unless the line is layout geometry
#                    (rect/pos/size/width/height/spacing/x/y/zoom/... — screen math, not domain math)
#   1  decision      an if / else-if / match arm whose body neither draws nor emits
#                    (a branch choosing what to render is UI; one choosing what to do is logic)
#   0  everything else — ui.*, egui::*, widget builders, closures, format!/t() display strings,
#                    emitting Input (`out.push(..)`, `Input::X`, `vm.on(..)`, `.send(tab, msg)`),
#                    a loop over a literal list of widgets (`for (k, v) in [..]`), and a match arm
#                    that maps to a constant (`Route::Home => "nav.home"` is a lookup table)
#
# A line carrying a UI or emit token scores only its infra call, if any: drawing with a value is
# not computing it. A service handle's .clone()/.as_ref() is not a call into the service.
# Calibrated on arcana-desktop-rust 34747ae: every pages/*/view.rs and chrome function scores
# <= 6; the shell's effect/command state machines (apply 39, execute 20, new 12, answer_dialog 14,
# navigate_inner 7) score above it.
_UI_TOKEN = re.compile(
    r"\bui\b|egui(_\w+)?::|\bpainter\b|\|ui\||RichText|Color32|Stroke\b|\bcx\b|\bctx\b|"
    r"\.clicked\(|\.changed\(|\.hovered\(|\.dragged\(|\.secondary_clicked\(|\bresponse\b|"
    r"request_focus|lost_focus|has_focus|\.show\(|\bwidgets?::|\bformat!|\bt\(|\btheme::|\bicon::")
_EMIT = re.compile(
    r"Input::|\b(out|outs|output|inputs?|run\w*|fx|effects?|actions?|cmds|msgs|messages)\."
    r"(push|extend)\(|\bemit\(|\.on\(|\.dispatch\(|\.send\(")
_INFRA_CALL = re.compile(
    r"\b(?=[a-z_])[a-z0-9_]*(svc|services?|repo|repository|repositories|dao|plugin_host|host|"
    r"settings|db|sync|unit_of_work|uow)[a-z0-9_]*(\s*\.\s*[a-z_]\w*)*\s*(\.|::)\s*"
    r"(?!(?:clone|as_ref|to_owned|borrow)\b)[a-z_]\w*\s*(::<[^>]*>)?\(")
_INFRA_TYPE_CALL = re.compile(r"\b[A-Z]\w*(Service|Repository|Dao|Host|UnitOfWork)::\w+\s*\(")
_FIELD_ASSIGN = re.compile(r"\b(self|[a-z_]\w*)((?:\.\w+)+)\s*=(?!=)")
_COMPOUND = re.compile(r"\b\w+(?:\.\w+)*\s*[+\-*/%]=")
_MUTATORS = (r"insert|remove|push|push_back|push_front|pop|pop_front|pop_back|retain|clear|"
             r"truncate|extend|drain|append|take|replace|sort|sort_by|sort_by_key|dedup")
_MUTATOR = re.compile(r"\.(" + _MUTATORS + r")\s*\(")
_AGGREGATE = re.compile(r"\.(sum|product)\s*(::<[^>]*>)?\(\)|\.fold\(")
_LOOP = re.compile(r"^\s*(for\b.*\bin\b|while\b|loop\b)")
_LITERAL_LOOP = re.compile(r"^\s*for\b.*\bin\s*&?\[")
_DECISION = re.compile(r"^\s*(\}\s*else\s+)?if\b|=>")
_CONST_ARM = re.compile(r"=>\s*(\"[^\"]*\"|-?\d[\w.]*|true|false|None|[A-Z][\w:]*(\([^()]*\))?)\s*,?\s*$")
_ARITH = re.compile(r"[\w)\]]\s*(?<![-=<>!])[+\-*/%](?![=>])\s*[\w(&]")
_GEOMETRY = re.compile(
    r"\b(rect|pos|pos2|vec2|size|width|height|w|h|x|y|dx|dy|min|max|left|right|top|bottom|"
    r"center|origin|zoom|scale|step|spacing|margin|padding|offset|radius|stroke|angle|line|col|"
    r"row|px|pt|font|len|available\w*|index|idx|i|j|k|n)\b", re.I)
_UI_TYPE = re.compile(r"egui|Visuals|Style\b|\bUi\b|Frame|Painter|Response|Color32|Stroke|Rect|"
                      r"Pos2|Vec2|Rounding|CornerRadius|Margin|Layout|TextEdit|Galley|LayoutJob|"
                      r"Font\w*|Shape|Mesh|Shadow")


def _code_only(line: str) -> str:
    return re.sub(r'"(\\.|[^"\\])*"|\'(\\.|[^\'\\])\'|//.*$', '""', line)


def _block(code: list[str], idx: int) -> list[str]:
    """The line plus the brace block it opens (the `{` may be a few lines down, after a
    multi-line condition or a literal array)."""
    depth, opened = 0, False
    for j in range(idx, min(len(code), idx + 400)):
        for ch in code[j]:
            if ch == "{":
                depth += 1
                opened = True
            elif ch == "}":
                depth -= 1
                if opened and depth <= 0:
                    return code[idx: j + 1]
        if not opened and (j - idx > 12 or code[j].rstrip().endswith((",", ";"))):
            break
    return code[idx: idx + 1]


def _draws_or_emits(lines: list[str]) -> bool:
    return any(_UI_TOKEN.search(c) or _EMIT.search(c) for c in lines)


def _ui_locals(code: list[str]) -> set[str]:
    """Names bound to UI values: `v: &mut Visuals` parameters and `let mut v = Visuals::dark()`."""
    names = set()
    for c in code[:1]:
        for m in re.finditer(r"\b(\w+)\s*:\s*&?(?:mut\s+)?([\w:<>' ]+)", c):
            if _UI_TYPE.search(m.group(2)):
                names.add(m.group(1))
    for k, c in enumerate(code):
        m = re.match(r"\s*let\s+(?:mut\s+)?(\w+)\s*(?::\s*([\w:<>]+))?\s*=\s*(.*)", c)
        if m and (_UI_TYPE.search(m.group(2) or "") or _UI_TYPE.search(" ".join(code[k:k + 4]))):
            names.add(m.group(1))
    return names


def _mutated(line: str) -> str | None:
    """Receiver of the first collection mutator on the line (`self.tabs.insert(..)` -> self)."""
    m = re.search(r"\b(\w+)(?:\.\w+)*\s*\.(?:" + _MUTATORS + r")\s*\(", line)
    return m.group(1) if m else None


def _logic_points(body: list[str], trace: list | None = None) -> tuple[int, dict[str, int]]:
    """(score, {construct: count}) for one function body (header line included). `trace`, if
    given, receives (line offset, points, construct) per scoring line."""
    code = [_code_only(l) for l in body]
    ui_locals = _ui_locals(code)
    fn_locals = {m.group(1) for c in code
                 if (m := re.match(r"\s*let\s+mut\s+(\w+)\b", c))}
    hits: dict[str, int] = {}
    score = 0
    for idx, c in enumerate(code[1:], 1):
        s = c.strip()
        if not s or s.startswith(("#[",)):
            continue
        cands: list[tuple[int, str]] = []
        if _INFRA_CALL.search(c) or _INFRA_TYPE_CALL.search(c):
            cands.append((3, "infra call"))
        if not (_UI_TOKEN.search(c) or _EMIT.search(c)):
            if _LOOP.match(c):
                if not _LITERAL_LOOP.match(c) and not _draws_or_emits(_block(code, idx)):
                    cands.append((2, "aggregation"))
            elif _AGGREGATE.search(c):
                cands.append((2, "aggregation"))
            fa = _FIELD_ASSIGN.search(c)
            if _COMPOUND.search(c):
                if not _GEOMETRY.search(c):  # `x += step` on a screen coordinate is layout
                    cands.append((2, "mutation"))
            elif (_MUTATOR.search(c) and _mutated(c) not in fn_locals) or (
                    fa and fa.group(1) not in ui_locals):
                cands.append((2, "mutation"))
            if _DECISION.search(c) and not _CONST_ARM.search(c) \
                    and not _draws_or_emits(_block(code, idx)):
                cands.append((1, "decision"))
            rhs = c.split("=", 1)[-1] if re.search(r"[^=!<>]=[^=]", c) else c
            if _ARITH.search(rhs) and not _GEOMETRY.search(c) and "->" not in c:
                cands.append((1, "arithmetic"))
        if cands:
            w, kind = max(cands)
            if trace is not None:
                trace.append((idx, w, kind))
            score += w
            hits[kind] = hits.get(kind, 0) + 1
    return score, hits


def check_boundary_complexity(ctx, check) -> list[Violation]:
    max_lines = int(check.params.get("max_method_lines", 20))
    max_logic = int(check.params.get("max_logic_points", 6))
    by_logic = getattr(ctx.profile, "boundary_measure", "lines") == "logic"
    out = []
    for rel, lines in _layer_files(ctx, _boundary_layers(ctx)):
        # ViewModels are where client logic is supposed to live (rule 06 is about the View), and
        # a build script is not application code.
        if _VIEWMODEL_FILE.search("/" + rel) or Path(rel).name == "build.rs":
            continue
        ext = Path(rel).suffix
        pat = _FUNC_START.get(ext)
        if pat is None:
            continue
        for idx, line in enumerate(lines):
            m = pat.match(line)
            if not m or _NOT_A_FUNC.match(line):
                continue
            nm = re.search(r"(?:func|fun|fn|def|function)\s+(\w+)|(\w+)\s*\(", line)
            name = (nm.group(1) or nm.group(2)) if nm else "?"
            if _is_ui_block(name, lines, idx, ext):
                continue
            if ext == ".py":
                n = _indent_body_len(lines, idx, len(m.group(1)))
            else:
                n = _brace_body_len(lines, idx)
            if by_logic:
                pts, hits = _logic_points(lines[idx: idx + n])
                if pts > max_logic:
                    what = ", ".join(f"{k} x{v}" for k, v in sorted(hits.items()))
                    out.append(_v(rel, idx + 1,
                                  f"Business logic in boundary method '{name}': {pts} logic points "
                                  f"(max {max_logic}; {what})",
                                  "Move the decisions, calculations and service calls into the "
                                  "ViewModel; keep the View to drawing State and emitting Input."))
                continue
            if n > max_lines:
                out.append(_v(rel, idx + 1,
                              f"{n}-line method '{name}' in boundary "
                              f"(max {max_lines})",
                              "Move the logic into the Service/ViewModel; keep the boundary to delegation."))
    return out


# ---------- 08 test-coverage: a test suite exists ----------

def check_test_dir_exists(ctx, check) -> list[Violation]:
    root = ctx.project_root
    for path in root.rglob("*"):
        rel_parts = path.relative_to(root).parts
        if any(p in _SKIP_DIRS for p in rel_parts) or len(rel_parts) > 8:
            continue
        name = path.name
        if path.is_dir() and (name.lower() in _TEST_DIR_NAMES or name.endswith("Tests")):
            return []
        if path.is_file() and _TEST_FILE_RE.search(name):
            return []
        if path.is_file() and path.suffix == ".rs" and "#[cfg(test)]" in _head(path):
            return []
    return [_v(".", 0, "No test directory or test files found",
               "Add a test suite (tests/, src/test, *Tests target, *_test.go, *.spec.ts ...).")]


def _head(path: Path, limit: int = 200_000) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")[:limit]
    except OSError:
        return ""


# ---------- 12 view-no-service: views reach services only through a ViewModel ----------

_VIEWMODEL_FILE = re.compile(r"view[-_.]?model|viewmodel|(^|[/_.-])vm\.|presenter|store\.|"
                             r"/stores?/|/composables?/|/hooks?/|/viewmodels?/", re.I)
_SERVICE_TARGET = re.compile(r"(^|/)services?(/|$)|service$|[-_.]service(\.|$)|usecases?(/|$)", re.I)
# Cross-cutting services a view legitimately needs even when they sit under domain/services:
# translation (a translate pipe *is* a view of the i18n service), navigation, theming, logging,
# user notifications. Rule 12 is about business services (UserService, OrderService ...).
# arcana-angular: all 6 first-pass hits were i18n.service / nav-graph.service.
_CROSS_CUTTING = re.compile(r"i18n|l10n|translat|locale|locali[sz]ation|nav(igation|[-_]?graph)?[-_.]?service|"
                            r"router|routing|theme|logger|logging|analytics|toast|notification|"
                            r"snackbar|dialog|modal", re.I)


def check_view_no_service_import(ctx, check) -> list[Violation]:
    out = []
    for e in ctx.edges:
        if e.source_layer not in ("presentation", "view") or ctx.profile.is_wiring_file(e.source_file):
            continue
        if _VIEWMODEL_FILE.search("/" + e.source_file):
            continue
        # Only domain/data services count: a UI service in core/ (toast, navigation) is fine.
        if e.target_layer not in ("domain", "data", "service"):
            continue
        target = e.target_import.rstrip("/")
        if _SERVICE_TARGET.search(target) and not _CROSS_CUTTING.search(target.rsplit("/", 1)[-1]):
            out.append(_v(e.source_file, e.line,
                          f"View imports a domain/data service directly: '{e.target_import}'",
                          "Call the service from the ViewModel and bind the view to its outputs."))
    return out


# ---------- 14 navgraph-typesafe: a navigation graph / route table exists ----------

_NAV_FILE = re.compile(r"nav[-_]?graph|navigation|router|routes|routing|approute|main_pages\.json|"
                       r"route\.(ts|kt|swift|ets|cs|tsx)$|(^|/)nav\.rs$", re.I)


def has_ui(ctx) -> bool:
    """True when some non-test source file declares a View / Activity type (profile.ui_markers).
    A profile without markers cannot tell, so it answers True: the project is judged as an app."""
    markers = [re.compile(m, re.M) for m in ctx.profile.ui_markers]
    if not markers:
        return True
    for rel in ctx.files:
        if _is_test_path(rel) or any(p in _SKIP_DIRS for p in Path(rel).parts):
            continue
        try:
            text = (ctx.source_root / rel).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if any(m.search(text) for m in markers):
            return True
    return False


def check_navgraph_exists(ctx, check) -> list[Violation] | None:
    # A headless core library (no View / Activity anywhere) has no screens to navigate between:
    # not applicable, rather than a violation. One UI type anywhere makes it an app again.
    if not has_ui(ctx):
        return None
    root = ctx.project_root
    for path in root.rglob("*"):
        rel_parts = path.relative_to(root).parts
        if any(p in _SKIP_DIRS for p in rel_parts) or _is_test_path("/".join(rel_parts)):
            continue
        # the whole relative path counts: vue keeps its routes in src/router/index.ts
        if path.is_file() and _NAV_FILE.search("/".join(rel_parts)):
            return []
    return [_v(".", 0, "No navigation graph / route definition file found",
               "Define routes in one typed NavGraph/route table instead of string literals.")]


# ---------- 17 service-no-db: no SQL / ORM queries in the service layer ----------

def _compile_patterns(patterns: list[str]) -> list[re.Pattern]:
    out = []
    for p in patterns:
        out.append(re.compile(p if ".*" in p else re.escape(p)))
    return out


# Generic call names that are only database access when the file shows database evidence:
# `exec.execute(` on an MCP tool executor matched ".execute(" (2026-11-16 false positive).
_WEAK_DB_PATTERNS = {".query(", ".execute("}
_DB_EVIDENCE = re.compile(
    r"sqlx|diesel|sea_orm|\bquery(_as|_scalar)?!|Executor<|MySqlPool|PgPool|SqlitePool|AnyPool|"
    r"JdbcTemplate|EntityManager|\bknex\b|PrismaClient|\*sql\.DB|\*gorm\.DB|"
    r"[\"'`]\s*(SELECT\s.+\sFROM|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM)\b", re.I)


def _split_patterns(check) -> tuple[list[re.Pattern], list[re.Pattern]]:
    raw = check.params.get("forbidden_patterns", [])
    strong = _compile_patterns([p for p in raw if p not in _WEAK_DB_PATTERNS])
    weak = _compile_patterns([p for p in raw if p in _WEAK_DB_PATTERNS])
    return strong, weak


def _db_hits(rel: str, lines: list[str], strong, weak, message: str) -> list[Violation]:
    evidence = any(_DB_EVIDENCE.search(line) for _, line in _code_lines(lines))
    out = []
    for n, line in _code_lines(lines):
        if any(p.search(line) for p in strong) or (evidence and any(p.search(line) for p in weak)):
            out.append(_v(rel, n, f"{message}: '{line.strip()[:80]}'",
                          "Move the query into a Repository and call it through its interface."))
    return out


def check_no_db_in_service(ctx, check) -> list[Violation]:
    strong, weak = _split_patterns(check)
    out = []
    for rel, lines in _layer_files(ctx, {"service"}, skip_di=False):
        out.extend(_db_hits(rel, lines, strong, weak, "Database access in service layer"))
    return out


def check_db_outside_repository(ctx, check) -> list[Violation]:
    """Unlayered backend: every file that is not repository/dao and still runs SQL is a violation."""
    strong, weak = _split_patterns(check)
    out = []
    for ext in ctx.profile.file_extensions:
        for fpath in ctx.profile.source_files(ctx.source_root, ext):
            rel = str(fpath.relative_to(ctx.source_root))
            if _is_test_path(rel) or _content_layer(ctx.profile, rel) in {"repository", "dao"}:
                continue
            try:
                lines = fpath.read_text(encoding="utf-8", errors="ignore").splitlines()
            except OSError:
                continue
            if fpath.suffix == ".rs":
                lines = blank_rust_cfg_test(lines)
            out.extend(_db_hits(rel, lines, strong, weak,
                                "Database access outside a repository/dao layer (project has no layers)"))
    return out


# ---------- 19 transaction-at-service: no transaction annotations outside the service ----------

def check_transaction_placement(ctx, check) -> list[Violation]:
    annotations = check.params.get("annotations", [])
    forbidden = set(check.params.get("forbidden_layers", ["controller"]))
    pats = [re.compile(re.escape(a) + r"\b") for a in annotations]
    out = []
    for rel, lines in _layer_files(ctx, forbidden, skip_di=False):
        for n, line in _code_lines(lines):
            if any(p.search(line) for p in pats):
                out.append(_v(rel, n, f"Transaction boundary in '{ctx.profile.classify_file(rel)}': "
                                      f"'{line.strip()[:80]}'",
                              "Put the transaction on the Service method that owns the unit of work."))
    return out


# ---------- 22 module-boundary: modules meet only through each other's public surface ----------
# Fowler (Presentation Domain Data Layering): once a layer grows, "split your top level into domain
# oriented modules which are internally layered". The layer rules cannot see one module reaching
# into another's internals; this check can. A module is a directory directly under one of the
# profile's modules.roots that contains files (features/users/..., not a flat screens/Home.kt).

_SHARED_MODULES = {"shared", "common", "core", "ui", "components"}


def _module_of(path: str, roots: list[str]) -> str | None:
    p = "/" + path.strip("/")
    for root in roots:
        i = p.find("/" + root)
        if i < 0:
            continue
        rest = p[i + 1 + len(root):].split("/")
        if len(rest) >= 2 and rest[0]:  # a directory under the root, with something inside it
            return root + rest[0]
    return None


def _is_public(target: str, module: str, patterns: list[str]) -> bool:
    from fnmatch import fnmatch
    inside = target.split(module, 1)[-1].strip("/")
    name = inside.rsplit("/", 1)[-1]
    stem = name.split(".")[0]
    for pat in patterns:
        if pat.endswith("/") and (inside + "/").startswith(pat):
            return True
        if fnmatch(name, pat) or fnmatch(stem, pat) or fnmatch(name, pat.rsplit(".", 1)[0]):
            return True
    return False


def check_module_public_api_only(ctx, check) -> list[Violation] | None:
    roots = ctx.profile.module_roots
    if not roots:
        return None
    modules = set()
    for ext in ctx.profile.file_extensions:
        for fpath in ctx.profile.source_files(ctx.source_root, ext):
            m = _module_of(str(fpath.relative_to(ctx.source_root)), roots)
            if m:
                modules.add(m)
    if len(modules) < 2:
        return None  # nothing to keep apart
    public = ctx.profile.module_public or ["index", "public-api", "api/"]
    out = []
    for e in ctx.edges:
        src, tgt = _module_of(e.source_file, roots), _module_of(e.target_import, roots)
        if not src or not tgt or src == tgt:
            continue
        if tgt.rsplit("/", 1)[-1].lower() in _SHARED_MODULES or _is_public(e.target_import, tgt, public):
            continue
        out.append(_v(e.source_file, e.line,
                      f"Module '{src}' reaches into '{tgt}' internals: '{e.target_import}'",
                      f"Expose what is needed from '{tgt}' through its public API ({', '.join(public)})."))
    return out


# ---------- 16 controller-service-repo-dao: web handlers must live in the controller layer ----------
#
# 2026-11-16: Desktop KM scored 99.4 PASS. Four template crates had controller/service/repository/dao,
# so the project counted as layered — while the 13 crates doing the real work had no layers at all and
# a 2,901-line routes.rs held 30 axum handlers with the business logic inline. Layer rules classify by
# PATH, so files outside every layer were invisible to them. This check looks at CONTENT: a file that
# defines HTTP handlers is boundary code, wherever it sits.

# axum extractors in a fn signature. Narrow on purpose (critical rule): a plain fn taking `Path`
# from std does not match, because the extractor form is `Path(x): Path<T>` / `State(s): State<T>`.
_RUST_HANDLER_SIG = re.compile(
    r"\b(?:State|Json|Query|Path|Form|Extension)\s*\(\s*[A-Za-z_(][^)]*\)\s*:\s*(?:axum::extract::)?"
    r"(?:State|Json|Query|Path|Form|Extension)\s*<")
_RUST_ASYNC_FN = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?async\s+fn\s+(\w+)")


def _rust_handlers(lines: list[str]) -> list[tuple[int, str]]:
    """(line, name) of async fns whose signature uses an axum extractor."""
    found = []
    for i, line in enumerate(lines):
        m = _RUST_ASYNC_FN.match(line)
        if not m:
            continue
        sig = []
        for j in range(i, min(i + 30, len(lines))):  # signature up to the opening brace
            sig.append(lines[j])
            if "{" in lines[j]:
                break
        if _RUST_HANDLER_SIG.search(" ".join(sig)):
            found.append((i + 1, m.group(1)))
    return found


def check_handlers_in_controller(ctx, _check) -> "list[Violation] | None":
    """Rust/axum only for now; other languages: not applicable (None, so the check is not counted
    as a pass it never made)."""
    if ".rs" not in ctx.profile.file_extensions or ctx.profile.category != "backend":
        return None
    out: list[Violation] = []
    for fpath in ctx.profile.source_files(ctx.source_root, ".rs"):
        rel = str(fpath.relative_to(ctx.source_root))
        if _is_test_path(rel) or _content_layer(ctx.profile, rel) == "controller":
            continue
        try:
            lines = blank_rust_cfg_test(fpath.read_text(encoding="utf-8", errors="ignore").splitlines())
        except OSError:
            continue
        hs = _rust_handlers(lines)
        if hs:
            names = ", ".join(n for _, n in hs[:5]) + (" …" if len(hs) > 5 else "")
            out.append(_v(rel, hs[0][0],
                          f"未分層的 HTTP handler:{len(hs)} 個({names})不在 controller 層",
                          "把 handler 移到 controller 層,業務邏輯移到 service(trait + impl/)"))
    return out
