"""Tests for repository inspection and safe creation (never overwriting)."""

import subprocess
from core import git_ops, gh_ops
from core.runner import CommandResult


def test_create_repo_requires_file_confirmation_and_never_overwrites_existing_remote(tmp_path, monkeypatch):
    (tmp_path / "README.md").write_text("# Demo\n", encoding="utf-8")

    # Mock gh repo view -> repo does not exist yet
    monkeypatch.setattr(gh_ops, "run_cmd", lambda args, cwd=None, timeout=60: CommandResult(False, 1, "", "404 Not Found", "gh repo view"))

    # Step 1: Without confirm_files=True, returns needs_file_confirmation
    res1 = git_ops.create_repository(str(tmp_path), "demo-repo", confirm_files=False)
    assert res1["ok"] is False
    assert res1.get("needs_file_confirmation") is True
    assert "README.md" in res1["scan"]["files"]

    # Step 2: Existing .git with remote must NEVER be overwritten
    subprocess.run(["git", "init", "-b", "main"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "remote", "add", "origin", "https://github.com/user/demo.git"], cwd=tmp_path, check=True, capture_output=True)

    res2 = git_ops.create_repository(str(tmp_path), "demo-repo", confirm_files=True)
    assert res2["ok"] is False
    assert "already has a Git remote" in res2["error"]


def test_create_repo_never_overwrites_existing_github_repo(tmp_path, monkeypatch):
    (tmp_path / "README.md").write_text("# Demo\n", encoding="utf-8")

    monkeypatch.setattr(
        gh_ops,
        "run_cmd",
        lambda args, cwd=None, timeout=60: CommandResult(True, 0, '{"name":"demo-repo","url":"https://github.com/u/demo-repo"}', "", "gh repo view"),
    )

    res = git_ops.create_repository(str(tmp_path), "demo-repo", confirm_files=True)
    assert res["ok"] is False
    assert "already exists" in res["error"]
