import pytest

from mcp_remote_suite.server.files import WorkspaceFiles
from mcp_remote_suite.server.security import AccessDeniedError, WorkspaceGuard


@pytest.fixture
def files(tmp_path):
    return WorkspaceFiles(WorkspaceGuard(tmp_path))


def test_write_then_read_roundtrip(files):
    n = files.write("notes/hello.txt", "hello world")
    assert n == len("hello world")
    assert files.read("notes/hello.txt") == "hello world"


def test_read_missing_file_raises(files):
    with pytest.raises(FileNotFoundError):
        files.read("does-not-exist.txt")


def test_list_reports_entries(files):
    files.write("a.txt", "aa")
    files.write("sub/b.txt", "bbb")
    entries = files.list(".")
    rendered = [e.render() for e in entries]
    # Top level: file a.txt and directory sub
    assert any(r.startswith("FILE: a.txt") for r in rendered)
    assert any(r.startswith("DIR: sub") for r in rendered)


def test_list_missing_directory_raises(files):
    with pytest.raises(FileNotFoundError):
        files.list("nope")


def test_write_outside_root_is_blocked(files):
    with pytest.raises(AccessDeniedError):
        files.write("../escape.txt", "x")
