"""Tests for Phase 3 branch operations, merge conflict abort, and repository cloning."""

import subprocess
from core import git_ops
from core.runner import CommandResult
from core.security import validate_clone_source


def _init_repo_with_commit(tmp_path):
    subprocess.run(["git", "init", "-b", "main"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True, capture_output=True)
    (tmp_path / "file.txt").write_text("line1\n", encoding="utf-8")
    subprocess.run(["git", "add", "--all"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, check=True, capture_output=True)


def test_branch_create_switch_merge_conflict_abort_delete(tmp_path):
    _init_repo_with_commit(tmp_path)

    # Create & switch to feature
    res_c = git_ops.create_branch(str(tmp_path), "feature", switch=True)
    assert res_c["ok"] is True

    (tmp_path / "file.txt").write_text("feature change\n", encoding="utf-8")
    subprocess.run(["git", "commit", "-am", "feature commit"], cwd=tmp_path, check=True, capture_output=True)

    # Switch back to main and make conflicting change
    assert git_ops.switch_branch(str(tmp_path), "main")["ok"] is True
    (tmp_path / "file.txt").write_text("main change\n", encoding="utf-8")
    subprocess.run(["git", "commit", "-am", "main commit"], cwd=tmp_path, check=True, capture_output=True)

    # Merge feature -> conflict
    m_res = git_ops.merge_branch(str(tmp_path), "feature")
    assert m_res["ok"] is False
    assert m_res["conflict"] is True
    assert m_res["merge_in_progress"] is True

    # List branches reports merge_in_progress
    lb = git_ops.list_branches(str(tmp_path))
    assert lb["merge_in_progress"] is True

    # Abort merge
    ab = git_ops.abort_merge(str(tmp_path))
    assert ab["ok"] is True
    assert git_ops.list_branches(str(tmp_path))["merge_in_progress"] is False

    # Delete unmerged branch without force -> fails with unmerged=True
    d_fail = git_ops.delete_branch(str(tmp_path), "feature", force=False)
    assert d_fail["ok"] is False
    assert d_fail["unmerged"] is True

    # Delete with force=True -> succeeds
    d_ok = git_ops.delete_branch(str(tmp_path), "feature", force=True)
    assert d_ok["ok"] is True


def test_clone_validation_and_non_overwrite(tmp_path, monkeypatch):
    assert validate_clone_source("https://github.com/octocat/Hello-World.git")[2] == "url"
    assert validate_clone_source("git@github.com:octocat/Hello-World.git")[2] == "url"
    assert validate_clone_source("octocat/Hello-World")[2] == "gh_slug"
    assert not validate_clone_source("--upload-pack=evil")[0]
    assert not validate_clone_source("https://github.com/a b")[0]

    # Existing destination folder must never be overwritten
    (tmp_path / "Hello-World").mkdir()
    res_exists = git_ops.clone_repository("octocat/Hello-World", str(tmp_path))
    assert res_exists["ok"] is False
    assert "already exists" in res_exists["error"]

    # Mocked clone into clean folder
    monkeypatch.setattr(git_ops, "run_cmd", lambda args, cwd=None, timeout=180: CommandResult(True, 0, "Cloning...", "", " ".join(args)))
    res_ok = git_ops.clone_repository("octocat/NewRepo", str(tmp_path))
    assert res_ok["ok"] is True
    assert res_ok["cloned_path"].endswith("NewRepo")
