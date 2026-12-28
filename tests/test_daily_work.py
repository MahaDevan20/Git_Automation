"""Tests for Phase 2 daily work operations."""

import subprocess
from core import git_ops


def _init_repo(tmp_path):
    subprocess.run(["git", "init", "-b", "main"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True, capture_output=True)


def test_daily_status_stage_unstage_diff_commit_history(tmp_path):
    _init_repo(tmp_path)
    f = tmp_path / "hello.py"
    f.write_text("print('v1')\n", encoding="utf-8")

    st1 = git_ops.get_repo_status(str(tmp_path))
    assert st1["ok"] is True
    assert "hello.py" in st1["untracked"]

    assert git_ops.stage_files(str(tmp_path), ["hello.py"])["ok"] is True
    st2 = git_ops.get_repo_status(str(tmp_path))
    assert any(item["file"] == "hello.py" for item in st2["staged"])

    assert git_ops.unstage_files(str(tmp_path), ["hello.py"])["ok"] is True
    st3 = git_ops.get_repo_status(str(tmp_path))
    assert st3["staged"] == []
    assert "hello.py" in st3["untracked"]

    # Stage all and commit
    assert git_ops.stage_files(str(tmp_path), stage_all=True)["ok"] is True
    c_res = git_ops.commit_changes(str(tmp_path), "Initial commit")
    assert c_res["ok"] is True

    # Modify and check diff
    f.write_text("print('v2')\n", encoding="utf-8")
    diff_res = git_ops.get_file_diff(str(tmp_path), "hello.py", staged=False)
    assert diff_res["ok"] is True
    assert "+print('v2')" in diff_res["diff"]

    # History
    hist = git_ops.get_commit_history(str(tmp_path))
    assert hist["ok"] is True
    assert len(hist["commits"]) == 1
    assert hist["commits"][0]["subject"] == "Initial commit"


def test_daily_commit_runs_safety_scanner(tmp_path):
    _init_repo(tmp_path)
    (tmp_path / ".env").write_text("API_KEY=secret\n", encoding="utf-8")
    git_ops.stage_files(str(tmp_path), stage_all=True)

    res = git_ops.commit_changes(str(tmp_path), "Add env", confirm_warnings=False)
    assert res["ok"] is False
    assert res.get("needs_warning_confirmation") is True

    res_confirmed = git_ops.commit_changes(str(tmp_path), "Add env", confirm_warnings=True)
    assert res_confirmed["ok"] is True
