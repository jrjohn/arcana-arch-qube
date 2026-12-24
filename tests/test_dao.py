"""The raw access layer against the real file system, real git and a stand-in Claude client."""
import subprocess
import sys
import types

import pytest

from arch_qube.dao.yaml_dao import InvalidYamlError
from arch_qube.di_container import DIContainer


@pytest.fixture
def di():
    return DIContainer()


def test_read_drops_undecodable_bytes_but_read_bytes_keeps_them(di, tmp_path):
    (tmp_path / "f").write_bytes("é".encode() + b"\xff!")
    assert di.file_dao.read(tmp_path / "f") == "é!"
    assert di.file_dao.read_bytes(tmp_path / "f").endswith(b"\xff!")


def test_walk_does_not_enter_rejected_directories(di, tmp_path):
    for d in ("keep/inner", "skip/inner"):
        (tmp_path / d).mkdir(parents=True)
        (tmp_path / d / "f").write_text("")
    seen = {str(d.relative_to(tmp_path)): (sub, files)
            for d, sub, files in di.file_dao.walk(tmp_path, lambda n: n != "skip")}
    assert seen == {".": (["keep"], []), "keep": (["inner"], []), "keep/inner": ([], ["f"])}


def test_yaml_empty_is_none_and_broken_is_an_error(di, tmp_path):
    (tmp_path / "e.yaml").write_text("")
    (tmp_path / "b.yaml").write_text("a: [")
    assert di.yaml_dao.load(tmp_path / "e.yaml") is None
    with pytest.raises(InvalidYamlError):
        di.yaml_dao.load(tmp_path / "b.yaml")


def _git(cwd, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                   cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def git_repo(tmp_path):
    """main has a.py; the checked-out branch adds src/b.py and c.md, and deletes nothing."""
    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "a.py").write_text("A = 1\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "a")
    _git(tmp_path, "checkout", "-qb", "feature")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "b.py").write_text("B = 1\n")
    (tmp_path / "c.md").write_text("c\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "b")
    return tmp_path


def test_git_lists_what_the_branch_changed(di, git_repo):
    assert di.git_dao.changed_names(git_repo, "main") == ["c.md", "src/b.py"]
    assert di.git_dao.changed_names(git_repo, "no-such-branch") == []


def test_changed_files_keeps_only_the_profiles_extensions(di, git_repo):
    assert di.source_repository.changed_files(git_repo, "main", [".py"]) == ["src/b.py"]
    # git names files from the repository root, so a sub-directory finds none (README: --diff-only)
    assert di.source_repository.changed_files(git_repo / "src", "main", [".py"]) == []


def test_git_missing_means_no_changes(di, tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert di.git_dao.changed_names(tmp_path, "main") == []


def _install_client(monkeypatch, content):
    class Client:
        def __init__(self, api_key):
            self.messages = self

        def create(self, **request):
            Client.request = request
            return types.SimpleNamespace(content=content,
                                         usage=types.SimpleNamespace(input_tokens=3, output_tokens=2))
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=Client))
    return Client


def test_claude_reply_and_request(di, monkeypatch):
    client = _install_client(monkeypatch, [types.SimpleNamespace(text="hi")])
    assert di.claude_dao.connect("k") is True
    reply = di.claude_dao.complete("m", "sys", "usr")
    assert (reply.text, reply.input_tokens, reply.output_tokens) == ("hi", 3, 2)
    assert client.request["model"] == "m" and client.request["system"] == "sys"
    assert client.request["messages"] == [{"role": "user", "content": "usr"}]


def test_claude_reply_without_text(di, monkeypatch):
    _install_client(monkeypatch, [])
    di.claude_dao.connect("k")
    assert di.claude_dao.complete("m", "s", "u").text is None


def test_claude_package_missing(di, monkeypatch):
    monkeypatch.setitem(sys.modules, "anthropic", None)
    assert di.claude_dao.connect("k") is False
