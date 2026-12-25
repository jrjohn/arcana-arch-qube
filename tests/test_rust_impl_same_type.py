"""2026-12-10: rule 03 flagged Rust files that ARE the implementation they import.

Rust spreads one implementation over several files (child modules doing `use super::FooImpl;
impl FooImpl {..}`, `impl Trait for FooImpl` in a sibling file, private `fn f(d: &FooImpl)`
helpers). On the Somnics bot 10 of 13 critical hits were these. Control pair: the same-type
files pass, while another Impl, a factory, and a non-impl file naming FooImpl are still caught."""
from pathlib import Path

from arch_qube.profiles.loader import load_profile
from arch_qube.domain.import_graph import ImportEdge
from tests.support import check_impl_import_restriction

ROOT = Path(__file__).parent / "fixtures" / "rust_impl_same_type"
PROFILES_DIR = Path(__file__).parent.parent / "src" / "arch_qube" / "profiles"


def _edge(src: str, target: str) -> ImportEdge:
    return ImportEdge(src, target, None, None, 1)


def _flagged(edges):
    return sorted(v.file for v in check_impl_import_restriction(
        edges, load_profile(PROFILES_DIR, "rust"), ROOT))


def test_files_of_the_same_implementation_are_not_reported():
    edges = [
        _edge("src/impl/foo_impl/extra.rs", "src/impl/foo_impl/FooImpl"),
        _edge("src/impl/foo_ext_impl.rs", "src/FooImpl"),
        _edge("src/impl/foo_helpers.rs", "src/FooImpl"),
    ]
    assert _flagged(edges) == []


def test_real_violations_are_still_reported():
    edges = [
        _edge("src/impl/qux_impl.rs", "src/r#impl/foo_impl/FooImpl"),   # Impl -> other Impl
        _edge("src/impl/factory.rs", "src/FooImpl"),                    # uses, does not extend
        _edge("src/handler/foo_handler.rs", "src/r#impl/foo_impl/FooImpl"),  # outside impl/
    ]
    assert _flagged(edges) == ["src/handler/foo_handler.rs", "src/impl/factory.rs",
                               "src/impl/qux_impl.rs"]


def test_without_source_root_behaviour_is_unchanged():
    edges = [_edge("src/impl/foo_impl/extra.rs", "src/impl/foo_impl/FooImpl")]
    assert len(check_impl_import_restriction(edges, load_profile(PROFILES_DIR, "rust"))) == 1
