"""Without a grammar the line parsers take over; on ordinary code they must find the same imports."""
import pytest

from arch_qube.di_container import DIContainer
from arch_qube.services.parsing.import_targets import dotted_to_layer_path

SOURCES = {
    "go": ("main.go", 'package a\n\nimport "fmt"\n\nimport (\n\t// "not/this"\n\t"m/internal/dao"\n)\n\n'
                      'func F() string { return "/api/service/x" }\nvar X = 1\n', {"fmt", "m/internal/dao"}),
    "python": ("app/a.py", "import os\nfrom app.dao import x\n", {"os", "dao"}),
    "springboot": ("src/main/java/A.java", "package a;\nimport com.x.dao.impl.UserDaoImpl;\n", {"dao/impl"}),
    "rust": ("crates/x/src/b.rs", "use crate::dao::{A, b::C};\npub use ::serde::Serialize;\nuse super::k::{\n  D, // d\n  E,\n};\n"
                                  "#[cfg(test)]\nmod tests { use crate::fake::F; }\n",
             {"crates/x/src/dao/A", "crates/x/src/dao/b/C", "serde::Serialize", "crates/x/src/k/D", "crates/x/src/k/E"}),
}


@pytest.mark.parametrize("disabled", ["", "all"])
@pytest.mark.parametrize("framework", SOURCES)
def test_same_imports_with_and_without_tree_sitter(tmp_path, monkeypatch, framework, disabled):
    monkeypatch.setenv("ARCH_QUBE_NO_TREE_SITTER", disabled)
    rel, text, expected = SOURCES[framework]
    (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / rel).write_text(text)
    di = DIContainer()
    profile = di.profile_repository.find(framework)
    graph = di.import_graph_service.build(tmp_path, profile)
    assert {e.target_import for e in graph.edges} == expected
    mode = di.import_graph_service.describe_parsers(graph, profile)[(tmp_path / rel).suffix]
    assert mode["files"] == {"tree_sitter": int(not disabled), "regex": int(bool(disabled))}


def test_rust_child_modules_and_workspace_crates(tmp_path):
    files = {"crates/a-lib/Cargo.toml": '[package]\nname = "a-lib"\n',
             "crates/b/Cargo.toml": '[package]\nname = "b"\n',
             "crates/b/src/shell.rs": "", "crates/b/src/impl.rs": "",
             "crates/b/src/lib.rs": "use a_lib::dao::X;\nuse shell::Shell;\npub use r#impl::FooImpl;\n"}
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)
    di = DIContainer()
    edges = di.import_graph_service.build(tmp_path, di.profile_repository.find("rust")).edges
    # `pub use r#impl::..` re-exports the module's own child: structure, not a dependency
    assert {e.target_import for e in edges} == {"crates/a-lib/src/dao/X", "crates/b/src/shell/Shell"}


def test_dotted_names():
    assert dotted_to_layer_path("com.x.dao.impl.UserDaoImpl") == "dao/impl"
    assert dotted_to_layer_path("app.service") == "service"
    assert dotted_to_layer_path("os.path") == "os/path"
