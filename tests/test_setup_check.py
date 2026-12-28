"""Tests for setup_check module."""

from core.runner import CommandResult
from core import setup_check


def test_setup_check_all_ok(monkeypatch):
    def fake_run(args, cwd=None, timeout=60, env_overrides=None):
        cmd = " ".join(args)
        if args[:2] == ["git", "--version"]:
            return CommandResult(True, 0, "git version 2.45.0", "", cmd)
        if args[:2] == ["gh", "--version"]:
            return CommandResult(True, 0, "gh version 2.50.0", "", cmd)
        if args[:3] == ["gh", "auth", "status"]:
            return CommandResult(True, 0, "", "Logged in to github.com account octocat (keyring)", cmd)
        if args == ["git", "config", "--global", "user.name"]:
            return CommandResult(True, 0, "Octo Cat", "", cmd)
        if args == ["git", "config", "--global", "user.email"]:
            return CommandResult(True, 0, "octo@example.com", "", cmd)
        return CommandResult(False, 1, "", "unexpected", cmd)

    monkeypatch.setattr(setup_check, "run_cmd", fake_run)
    res = setup_check.check_setup()
    assert res["ready"] is True
    assert res["gh"]["user"] == "octocat"
    assert res["issues"] == []


def test_setup_check_missing_gh_and_identity(monkeypatch):
    def fake_run(args, cwd=None, timeout=60, env_overrides=None):
        cmd = " ".join(args)
        if args[:2] == ["git", "--version"]:
            return CommandResult(True, 0, "git version 2.45.0", "", cmd)
        if args[:2] == ["gh", "--version"]:
            return CommandResult(False, 127, "", "Executable not found: gh", cmd, not_found=True)
        return CommandResult(False, 1, "", "", cmd)

    monkeypatch.setattr(setup_check, "run_cmd", fake_run)
    res = setup_check.check_setup()
    assert res["ready"] is False
    issue_ids = {i["id"] for i in res["issues"]}
    assert "gh_missing" in issue_ids
    assert "git_identity" in issue_ids
