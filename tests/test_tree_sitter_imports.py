"""Regression net for import parsing: comments, strings and multi-line imports, per language.

The line-regex parsers (arch-qube <= 0.5.7) counted `// import x from 'y'` and imports written
inside strings/docstrings as real dependencies, and missed imports spanning several lines.
Each case below writes one file and checks the exact targets the import graph sees:
every expected target is present, and nothing named "fake" (only ever in a comment or a
string) is."""
from pathlib import Path

import pytest

from arch_qube.profiles.loader import load_profile
from arch_qube.scanners.import_graph import build_import_graph

PROFILES = Path(__file__).parent.parent / "src" / "arch_qube" / "profiles"

# (id, framework, file, content, expected targets)
CASES = [
    # ---------------------------------------------------------------- python
    ("python-a-comment", "python", "app/m.py",
     "import acme.alpha\n# import acme.fake_line\n", {"acme/alpha"}),
    ("python-b-string", "python", "app/m.py",
     'import acme.alpha\nDOC = """\nfrom acme.fake_doc import x\nimport acme.fake_str\n"""\n',
     {"acme/alpha"}),
    ("python-c-multi", "python", "app/m.py",
     "import acme.alpha, acme.beta\nfrom acme.gamma import (\n    a,\n    b,\n)\n",
     {"acme/alpha", "acme/beta", "acme/gamma"}),
    # ---------------------------------------------------------------- typescript (angular)
    ("ts-a-comment", "angular", "src/app/m.ts",
     "import A from '@acme/alpha';\n// import D from '@acme/fake-line';\n"
     "/*\nimport E from '@acme/fake-block';\n*/\n", {"@acme/alpha"}),
    ("ts-b-string", "angular", "src/app/m.ts",
     "import A from '@acme/alpha';\nconst s = \"import F from '@acme/fake-string'\";\n"
     "const t = `\nimport G from '@acme/fake-template';\n`;\n", {"@acme/alpha"}),
    ("ts-c-multi", "angular", "src/app/m.ts",
     "import {\n  A,\n  B,\n} from '@acme/multi';\nimport C from '@acme/single';\n",
     {"@acme/multi", "@acme/single"}),
    # ---------------------------------------------------------------- tsx (react)
    ("tsx-a-comment", "react", "src/m.tsx",
     "import A from '@acme/alpha';\n// import D from '@acme/fake-line';\n"
     "export const V = () => <div>{/* import X from '@acme/fake-jsx' */}</div>;\n",
     {"@acme/alpha"}),
    ("tsx-b-string", "react", "src/m.tsx",
     "import A from '@acme/alpha';\nconst s = \"import F from '@acme/fake-string'\";\n",
     {"@acme/alpha"}),
    ("tsx-c-multi", "react", "src/m.tsx",
     "import {\n  A,\n  B,\n} from '@acme/multi';\n", {"@acme/multi"}),
    # ---------------------------------------------------------------- javascript (nodejs)
    ("js-a-comment", "nodejs", "src/m.js",
     "import A from '@acme/alpha';\n// import D from '@acme/fake-line';\n", {"@acme/alpha"}),
    ("js-b-string", "nodejs", "src/m.js",
     "import A from '@acme/alpha';\nconst s = \"import F from '@acme/fake-string'\";\n",
     {"@acme/alpha"}),
    ("js-c-multi", "nodejs", "src/m.js",
     "import {\n  A,\n  B,\n} from '@acme/multi';\n", {"@acme/multi"}),
    # ---------------------------------------------------------------- arkts (harmonyos)
    ("ets-a-comment", "harmonyos", "entry/src/main/ets/m.ets",
     "import A from '@acme/alpha';\n// import D from '@acme/fake-line';\n"
     "@Entry\n@Component\nstruct Page {\n  build() {\n    Column() {}\n  }\n}\n", {"@acme/alpha"}),
    ("ets-b-string", "harmonyos", "entry/src/main/ets/m.ets",
     "import A from '@acme/alpha';\nconst s: string = \"import F from '@acme/fake-string'\";\n",
     {"@acme/alpha"}),
    ("ets-c-multi", "harmonyos", "entry/src/main/ets/m.ets",
     "import {\n  A,\n  B,\n} from '@acme/multi';\n@Component\nstruct P { build() {} }\n",
     {"@acme/multi"}),
    # ---------------------------------------------------------------- kotlin (android)
    ("kotlin-a-comment", "android", "app/src/main/java/m.kt",
     "package p\nimport acme.alpha.A\n/*\nimport acme.fake.Block\n*/\n", {"acme/alpha/A"}),
    ("kotlin-b-string", "android", "app/src/main/java/m.kt",
     'package p\nimport acme.alpha.A\nval s = """\nimport acme.fake.Str\n"""\n', {"acme/alpha/A"}),
    ("kotlin-c-wildcard", "springboot", "src/main/kotlin/m.kt",
     "package p\nimport acme.alpha.*\nimport acme.beta.B\n", {"acme/alpha/", "acme/beta/B"}),
    # ---------------------------------------------------------------- java (springboot)
    ("java-a-comment", "springboot", "src/main/java/M.java",
     "package p;\nimport acme.alpha.A;\n/*\nimport acme.fake.Block;\n*/\nclass M {}\n",
     {"acme/alpha/A"}),
    ("java-b-string", "springboot", "src/main/java/M.java",
     'package p;\nimport acme.alpha.A;\nclass M { String s = """\nimport acme.fake.Str;\n"""; }\n',
     {"acme/alpha/A"}),
    ("java-c-wildcard", "springboot", "src/main/java/M.java",
     "package p;\nimport acme.alpha.*;\nimport static acme.beta.B.helper;\nclass M {}\n",
     {"acme/alpha/", "acme/beta/B/helper"}),
    # ---------------------------------------------------------------- swift (ios)
    ("swift-a-comment", "ios", "Sources/M.swift",
     "import Foundation\n// import FakeLine\n/* import FakeBlock */\n", {"Foundation"}),
    ("swift-b-string", "ios", "Sources/M.swift",
     'import Foundation\nlet s = "import FakeString"\n', {"Foundation"}),
    ("swift-c-attr", "ios", "Sources/M.swift",
     "import Foundation\n@testable import CoreKit\n", {"Foundation", "CoreKit"}),
    # ---------------------------------------------------------------- go
    ("go-a-comment", "go", "internal/m/m.go",
     'package m\nimport (\n\t"example.com/alpha"\n\t// "example.com/fake_line"\n'
     '\t/* "example.com/fake_block" */\n)\n', {"example.com/alpha"}),
    ("go-b-string", "go", "internal/m/m.go",
     'package m\nimport "example.com/alpha"\nvar s = `\nimport "example.com/fake_str"\n`\n',
     {"example.com/alpha"}),
    ("go-c-block", "go", "internal/m/m.go",
     'package m\nimport ( "example.com/one"; b "example.com/two" )\nimport (\n\t"fmt"\n\t'
     'x "example.com/three"\n)\n', {"example.com/one", "example.com/two", "fmt",
                                    "example.com/three"}),
    # ---------------------------------------------------------------- c / c++ (esp32)
    ("cpp-a-comment", "esp32", "main/m.cpp",
     '#include "drv/a.hpp"\n// #include "fake/line.hpp"\n/*\n#include "fake/block.hpp"\n*/\n',
     {"drv/a/hpp"}),
    ("cpp-b-string", "esp32", "main/m.cpp",
     '#include "drv/a.hpp"\nconst char* s = R"(\n#include "fake/str.hpp"\n)";\n', {"drv/a/hpp"}),
    ("c-c-conditional", "esp32", "main/m.c",
     '#ifdef X\n#include "drv/a.h"\n#else\n#include <drv/b.h>\n#endif\n',
     {"drv/a/h", "drv/b/h"}),
    # ---------------------------------------------------------------- rust
    ("rust-a-comment", "rust", "src/lib.rs",
     "use crate::alpha::A;\n// use crate::fake_line::X;\n/*\nuse crate::fake_block::Y;\n*/\n",
     {"src/alpha/A"}),
    ("rust-b-string", "rust", "src/lib.rs",
     'use crate::alpha::A;\nconst S: &str = "\nuse crate::fake_str::Z;\n";\n', {"src/alpha/A"}),
    ("rust-c-group", "rust", "src/lib.rs",
     "use crate::alpha::{\n    a,\n    b::{c, d},\n    // fake_in_group,\n};\n",
     {"src/alpha/a", "src/alpha/b/c", "src/alpha/b/d"}),
]


@pytest.mark.parametrize("framework,rel,content,expected",
                         [c[1:] for c in CASES], ids=[c[0] for c in CASES])
def test_import_targets(tmp_path, framework, rel, content, expected):
    f = tmp_path / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(content)
    profile = load_profile(PROFILES, framework)
    targets = {e.target_import for e in build_import_graph(tmp_path, profile)}
    assert not {t for t in targets if "fake" in t.lower()}, f"comment/string counted: {targets}"
    assert expected <= targets, f"missing {expected - targets}; got {targets}"


def test_fallback_is_reported_not_silent(tmp_path, monkeypatch):
    """With the grammar unavailable the regex parser runs, and the report says so."""
    from arch_qube.scanners.import_graph import import_parser_report
    f = tmp_path / "src/app/m.ts"
    f.parent.mkdir(parents=True)
    f.write_text("import A from '@acme/alpha';\n")
    profile = load_profile(PROFILES, "angular")

    build_import_graph(tmp_path, profile)
    assert import_parser_report(profile)[".ts"]["mode"].startswith("tree-sitter (typescript")

    monkeypatch.setenv("ARCH_QUBE_NO_TREE_SITTER", "typescript")
    targets = {e.target_import for e in build_import_graph(tmp_path, profile)}
    assert "@acme/alpha" in targets  # the regex still finds the plain import
    rep = import_parser_report(profile)[".ts"]
    assert rep["mode"].startswith("regex fallback") and rep["files"] == {"tree_sitter": 0, "regex": 1}


def test_barrel_reexport_of_own_child_is_structure(tmp_path):
    """index.ts `export ... from './impl/x'` is the module's own structure (like Rust's
    `pub use child::X`); a re-export reaching outside (`../other`) is a real dependency."""
    f = tmp_path / "src/app/repository/index.ts"
    f.parent.mkdir(parents=True)
    f.write_text("export { A } from './impl/a.impl';\nexport type {\n  B,\n} from '../service/b';\n")
    targets = {e.target_import for e in build_import_graph(tmp_path, load_profile(PROFILES, "angular"))}
    assert not any("impl" in t for t in targets), targets
    assert any("service/b" in t for t in targets), targets
