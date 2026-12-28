"""Tests for Phase 4 Pro Mode commit and branch options."""

import subprocess
from core import git_ops


def _init_repo(tmp_path):
    subprocess.run(["git", "init", "-b", "main"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True, capture_output=True)
    (tmp_path / "a.txt").write_text("hello\n", encoding="utf-8")
    subprocess.run(["git", "add", "--all"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "first"], cwd=tmp_path, check=True, capture_output=True)


def test_pro_amend_and_no_verify(tmp_path):
    _init_repo(tmp_path)
    res = git_ops.commit_changes(
        str(tmp_path),
        "amended message",
        amend=True,
        no_verify=True,
    )
    assert res["ok"] is True
    assert any("--amend" in cmd and "--no-verify" in cmd for cmd in res["commands"])

    hist = git_ops.get_commit_history(str(tmp_path))
    assert len(hist["commits"]) == 1
    assert hist["commits"][0]["subject"] == "amended message"


def test_pro_create_branch_without_switch_and_with_base(tmp_path):
    _init_repo(tmp_path)
    res = git_ops.create_branch(str(tmp_path), "hotfix", switch=False, base_ref="main")
    assert res["ok"] is True

    lb = git_ops.list_branches(str(tmp_path))
    assert lb["current"] == "main"
    assert "hotfix" in lb["local"]
