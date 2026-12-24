"""Which files are test code. Three deliberately different questions are asked by the checks:

* `is_test_path`  -- content rules and README claims: any test, mock or fixture source;
* `is_test_file` / `in_test_dir` -- the import graph: files that legitimately import an implementation;
* `is_rust_test`  -- Rust integration tests, benches and examples.
"""
from __future__ import annotations

import re

# Build output, VCS and report directories no project-wide walk enters.
SKIP_DIRS = {".git", "node_modules", "build", "dist", "target", ".gradle", ".build", "out",
             "coverage", ".scannerwork", "arch-qube-reports", "DerivedData", "Pods", "vendor"}

_GRADLE_TEST_SET = re.compile(r"(?:androidTest|test|testFixtures)(?:[A-Z]\w*)?")


def is_test_path(rel: str) -> bool:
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


_TEST_SOURCE_DIRS = {"test", "tests", "androidtest", "__tests__", "testfixtures"}


def in_test_dir(rel: str) -> bool:
    """A file inside a test source set: a directory named test/tests/androidTest, or an Xcode
    test target (<Target>Tests/, <Target>UITests/)."""
    dirs = rel.replace("\\", "/").split("/")[:-1]
    return any(d.lower() in _TEST_SOURCE_DIRS or d.endswith("Tests") for d in dirs)


def is_test_file(filename: str) -> bool:
    """Check if file is a test/spec/mock file."""
    lower = filename.lower()
    return any(p in lower for p in (".spec.", ".test.", "_test.", "_spec.", "mock.", "stub.", "fixture."))


def is_rust_test(rel: str) -> bool:
    """Integration tests (tests/), `tests.rs` / `*_tests.rs` test modules, benches and examples
    wire concrete types on purpose."""
    parts = rel.split("/")
    name = parts[-1]
    return (any(p in ("tests", "benches", "examples") for p in parts[:-1])
            or name == "tests.rs" or name.endswith("_tests.rs"))
