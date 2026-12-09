"""Import extraction from real syntax trees (tree-sitter).

The regex parsers read a file line by line, so they counted `// import x from 'y'`, an import
written inside a string or docstring, and missed imports that span several lines
(`import {\n A,\n} from './x'`, `use a::{\n b,\n}`, a Java wildcard `import a.b.*;`).
Here every import comes from a node the grammar says is an import statement, so comments and
string literals cannot produce one.

Each extractor returns targets in the same raw form the regex produced (module path, Java
dotted name, include path ...), so the rest of the import graph is unchanged.

A grammar that cannot be loaded is never skipped silently: the caller falls back to the regex
parser and `mode_for_ext()` reports that extension as "regex fallback (<reason>)".
Set ARCH_QUBE_NO_TREE_SITTER=all (or a comma list of grammar names) to force the fallback.
"""
from __future__ import annotations

import importlib
import os
import re
from typing import Iterator

# extension -> grammar name
LANG_BY_EXT: dict[str, str] = {
    ".rs": "rust",
    ".py": "python",
    ".ts": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
    # ArkTS has no published tree-sitter grammar; it is TypeScript plus struct/decorator syntax.
    # Its import statements are plain TS, and tree-sitter recovers around the struct bodies.
    ".ets": "typescript",
    ".vue": "typescript",  # only the <script> blocks are parsed
    ".tsx": "tsx",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "javascript",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".java": "java",
    ".swift": "swift",
    ".go": "go",
    ".c": "c",
    # .h is shared by C and C++ projects; the C++ grammar parses C headers' #include fine.
    ".h": "cpp",
    ".hpp": "cpp",
    ".hh": "cpp",
    ".hxx": "cpp",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".cs": "csharp",
}

_GRAMMARS: dict[str, tuple[str, str]] = {
    "rust": ("tree_sitter_rust", "language"),
    "python": ("tree_sitter_python", "language"),
    "typescript": ("tree_sitter_typescript", "language_typescript"),
    "tsx": ("tree_sitter_typescript", "language_tsx"),
    "javascript": ("tree_sitter_javascript", "language"),
    "kotlin": ("tree_sitter_kotlin", "language"),
    "java": ("tree_sitter_java", "language"),
    "swift": ("tree_sitter_swift", "language"),
    "go": ("tree_sitter_go", "language"),
    "c": ("tree_sitter_c", "language"),
    "cpp": ("tree_sitter_cpp", "language"),
    "csharp": ("tree_sitter_c_sharp", "language"),
}

_parsers: dict[str, object] = {}
_errors: dict[str, str] = {}

_COMMENT_TYPES = {"comment", "line_comment", "block_comment", "multiline_comment"}


def _disabled(lang: str) -> bool:
    v = os.environ.get("ARCH_QUBE_NO_TREE_SITTER", "").strip().lower()
    return v in ("1", "all", "true") or lang in {x.strip() for x in v.split(",")}


def get_parser(lang: str):
    """A tree_sitter.Parser for the grammar, or None (reason in load_error(lang))."""
    if _disabled(lang):
        return None
    if lang in _parsers:
        return _parsers[lang]
    if lang in _errors:
        return None
    try:
        import tree_sitter as ts
        mod_name, fn = _GRAMMARS[lang]
        lang_ptr = getattr(importlib.import_module(mod_name), fn)()
        parser = ts.Parser(ts.Language(lang_ptr))
    except Exception as e:  # missing wheel, ABI mismatch, ...
        _errors[lang] = f"{type(e).__name__}: {e}"[:160]
        return None
    _parsers[lang] = parser
    return parser


def load_error(lang: str) -> str | None:
    if _disabled(lang):
        return "disabled by ARCH_QUBE_NO_TREE_SITTER"
    return _errors.get(lang)


def mode_for_ext(ext: str) -> str:
    """'tree-sitter (<grammar>)' or 'regex fallback (<why>)' for one file extension."""
    lang = LANG_BY_EXT.get(ext)
    if lang is None:
        return "regex fallback (no tree-sitter grammar for this extension)"
    if get_parser(lang) is None:
        return f"regex fallback ({lang} grammar unavailable: {load_error(lang)})"
    note = {".ets": " — ArkTS parsed with the TypeScript grammar",
            ".vue": " — <script> blocks only"}.get(ext, "")
    return f"tree-sitter ({lang}{note})"


# ---------------------------------------------------------------- helpers

def _walk(node) -> Iterator:
    stack = [node]
    while stack:
        n = stack.pop()
        yield n
        stack.extend(reversed(n.children))


def _text_without_comments(node, src: bytes) -> str:
    """Node text with every comment inside it removed."""
    start, end = node.start_byte, node.end_byte
    cuts = sorted((c.start_byte, c.end_byte) for c in _walk(node) if c.type in _COMMENT_TYPES)
    out, pos = [], start
    for a, b in cuts:
        if a >= pos:
            out.append(src[pos:a])
            pos = b
    out.append(src[pos:end])
    return b" ".join(out).decode("utf-8", "replace")


def _line(node) -> int:
    return node.start_point[0] + 1


def _unquote(s: str) -> str:
    s = s.strip()
    if len(s) >= 2 and s[0] in "\"'`<" and s[-1] in "\"'`>":
        return s[1:-1]
    return s


def _vue_script_only(text: str) -> str:
    """Blank everything outside <script ...> ... </script>, keeping line numbers."""
    out, inside = [], False
    for ln in text.split("\n"):
        if not inside:
            m = re.search(r"<script\b[^>]*>", ln)
            if m:
                inside = True
                rest = ln[m.end():]
                if "</script>" in rest:
                    out.append(" " * m.end() + rest.split("</script>")[0])
                    inside = False
                else:
                    out.append(" " * m.end() + rest)
                continue
            out.append("")
        else:
            if "</script>" in ln:
                out.append(ln.split("</script>")[0])
                inside = False
            else:
                out.append(ln)
    return "\n".join(out)


# ---------------------------------------------------------------- extractors

def _py(root, src):
    for n in _walk(root):
        if n.type == "import_statement":
            for c in n.children_by_field_name("name"):
                name = c.child_by_field_name("name") if c.type == "aliased_import" else c
                yield _line(n), name.text.decode()
        elif n.type == "import_from_statement":
            m = n.child_by_field_name("module_name")
            if m is not None:
                yield _line(n), re.sub(r"\s+", "", m.text.decode())


# (line, target) pairs of `export ... from './x'` re-exports seen by the last _js() call
_last_reexports: set[tuple[int, str]] = set()


def _js(root, src):
    _last_reexports.clear()
    for n in _walk(root):
        if n.type in ("import_statement", "export_statement"):
            s = n.child_by_field_name("source")
            if s is not None:
                target = _unquote(s.text.decode())
                if n.type == "export_statement":
                    _last_reexports.add((_line(n), target))
                yield _line(n), target


def _jvm(root, src):
    for n in _walk(root):
        if n.type in ("import", "import_header", "import_declaration"):
            name = next((c for c in n.children
                         if c.type in ("qualified_identifier", "scoped_identifier", "identifier",
                                       "user_type")), None)
            if name is None:
                continue
            target = re.sub(r"\s+", "", name.text.decode())
            if any(c.type in ("*", "asterisk", "wildcard_import") for c in n.children):
                target += "."  # same form the regex gave (`import a.b.*` -> "a.b.")
            yield _line(n), target


def _swift(root, src):
    for n in _walk(root):
        if n.type == "import_declaration":
            ident = next((c for c in n.children if c.type == "identifier"), None)
            if ident is not None:
                # the module (`import struct Foo.Bar` imports from module Foo)
                yield _line(n), ident.text.decode().split(".")[0].strip()


def _go(root, src):
    for n in _walk(root):
        if n.type == "import_spec":
            p = n.child_by_field_name("path")
            if p is not None:
                yield _line(n), _unquote(p.text.decode())


def _c(root, src):
    for n in _walk(root):
        if n.type == "preproc_include":
            p = n.child_by_field_name("path")
            if p is not None and p.type in ("string_literal", "system_lib_string"):
                yield _line(n), _unquote(p.text.decode())


def _cs(root, src):
    for n in _walk(root):
        if n.type == "using_directive":
            kids = [c for c in n.children if c.type not in _COMMENT_TYPES]
            # plain `using A.B;` only (the regex skipped `using static` and aliases too)
            if len(kids) == 3 and kids[1].type in ("qualified_name", "identifier"):
                yield _line(n), kids[1].text.decode()


_EXTRACT = {
    "python": _py, "typescript": _js, "tsx": _js, "javascript": _js,
    "kotlin": _jvm, "java": _jvm, "swift": _swift, "go": _go, "c": _c, "cpp": _c, "csharp": _cs,
}


def extract_imports(ext: str, text: str) -> list[tuple[int, str]] | None:
    """(line, raw target) per import in `text`, or None when tree-sitter is unavailable for
    this extension (the caller must then use the regex parser)."""
    lang = LANG_BY_EXT.get(ext)
    if lang is None or lang == "rust":
        return None
    parser = get_parser(lang)
    if parser is None:
        return None
    if ext == ".vue":
        text = _vue_script_only(text)
    src = text.encode("utf-8", "replace")
    try:
        tree = parser.parse(src)
        return [(ln, t) for ln, t in _EXTRACT[lang](tree.root_node, src) if t]
    except Exception:
        return None


def is_reexport(line: int, target: str) -> bool:
    """Was (line, raw target) from the last extract_imports() call an `export ... from`?"""
    return (line, target) in _last_reexports


def rust_use_statements(text: str) -> list[tuple[int, bool, str]] | None:
    """(line, is_pub, use-tree text without comments) per `use` declaration, or None when the
    rust grammar is unavailable."""
    parser = get_parser("rust")
    if parser is None:
        return None
    src = text.encode("utf-8", "replace")
    try:
        tree = parser.parse(src)
    except Exception:
        return None
    out = []
    for n in _walk(tree.root_node):
        if n.type != "use_declaration":
            continue
        arg = n.child_by_field_name("argument")
        if arg is None:
            continue
        is_pub = any(c.type == "visibility_modifier" for c in n.children)
        out.append((_line(n), is_pub, _text_without_comments(arg, src)))
    return out
