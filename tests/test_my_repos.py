"""Tests for My Repos, account routes, and Home/Back navigation endpoints."""

import re
import app as app_module
from core import account, gh_ops
from core.runner import CommandResult


def test_gh_ops_list_visibility_delete(monkeypatch):
    monkeypatch.setattr(
        gh_ops,
        "run_cmd",
        lambda args, cwd=None, timeout=60: CommandResult(
            True, 0, '[{"name":"demo","nameWithOwner":"u/demo","visibility":"PRIVATE"}]', "", " ".join(args)
        ),
    )
    res_list = gh_ops.list_my_repos()
    assert res_list["ok"] is True
    assert len(res_list["repos"]) == 1

    res_vis = gh_ops.change_repo_visibility("u/demo", "public")
    assert res_vis["ok"] is True
    assert res_vis["visibility"] == "public"

    res_del = gh_ops.delete_gh_repo("u/demo")
    assert res_del["ok"] is True

    # Invalid repo format rejected
    assert gh_ops.change_repo_visibility("bad-name", "public")["ok"] is False
    assert gh_ops.delete_gh_repo("--flag")["ok"] is False


def test_account_change_repo_validation(monkeypatch):
    monkeypatch.setattr(
        account,
        "run_cmd",
        lambda args, cwd=None, timeout=60: CommandResult(True, 0, "", "", " ".join(args)),
    )
    assert account.change_repo("octocat/hello", "public")["ok"] is True
    assert account.change_repo("octocat/hello", "delete")["ok"] is True
    assert account.change_repo("invalid", "delete")["ok"] is False
    assert account.change_repo("octocat/hello", "unknown")["ok"] is False


def test_flask_home_and_repo_routes(monkeypatch):
    flask_app = app_module.create_app(port=5050)
    client = flask_app.test_client()

    resp = client.get("/", headers={"Host": "127.0.0.1:5050"})
    assert resp.status_code == 200
    m = re.search(r'<meta name="csrf-token" content="([^"]+)"', resp.text)
    assert m is not None
    csrf = m.group(1)

    monkeypatch.setattr(
        account,
        "run_cmd",
        lambda args, cwd=None, timeout=60: CommandResult(True, 0, '[]', "", " ".join(args)),
    )
    r_repos = client.post(
        "/api/repos",
        json={},
        headers={"Host": "127.0.0.1:5050", "X-CSRF-Token": csrf},
    )
    assert r_repos.status_code == 200
    assert r_repos.get_json()["ok"] is True
