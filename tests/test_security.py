import pytest

from mcp_remote_suite.server.security import AccessDeniedError, WorkspaceGuard


def test_resolve_keeps_paths_inside_root(tmp_path):
    guard = WorkspaceGuard(tmp_path)
    resolved = guard.resolve("sub/dir/file.txt")
    assert str(resolved).startswith(str(tmp_path.resolve()))


def test_resolve_allows_root_itself(tmp_path):
    guard = WorkspaceGuard(tmp_path)
    assert guard.resolve(".") == tmp_path.resolve()


@pytest.mark.parametrize(
    "evil",
    ["../escape.txt", "../../etc/passwd", "sub/../../outside.txt"],
)
def test_resolve_blocks_traversal(tmp_path, evil):
    guard = WorkspaceGuard(tmp_path)
    with pytest.raises(AccessDeniedError):
        guard.resolve(evil)


def test_root_is_created(tmp_path):
    root = tmp_path / "workspace"
    assert not root.exists()
    WorkspaceGuard(root)
    assert root.is_dir()
