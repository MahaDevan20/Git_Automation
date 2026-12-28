"""Tests for Host header validation, CSRF protection, and input validators."""

import re
import app as app_module
from core.security import (
    is_allowed_host,
    validate_branch_name,
    validate_folder_path,
    validate_git_identity,
    validate_repo_name,
)


def test_allowed_host():
    assert is_allowed_host("127.0.0.1:5050", 5050)
    assert is_allowed_host("localhost:5050", 5050)
    assert not is_allowed_host("evil.com", 5050)
    assert not is_allowed_host("127.0.0.1:9999", 5050)
    assert not is_allowed_host("", 5050)


def test_branch_and_repo_validators():
    assert validate_branch_name("main")[0]
    assert validate_branch_name("feature/login-1")[0]
    assert not validate_branch_name("-bad")[0]
    assert not validate_branch_name("bad..branch")[0]
    assert not validate_branch_name("bad branch")[0]
    assert not validate_branch_name("bad.lock")[0]

    assert validate_repo_name("my-app_1.0")[0]
    assert not validate_repo_name("..")[0]
    assert not validate_repo_name("bad/name")[0]


def test_identity_and_folder_validators(tmp_path):
    assert validate_git_identity("Alex", "alex@example.com")[0]
    assert not validate_git_identity("Alex\nEvil", "alex@example.com")[0]
    assert not validate_git_identity("Alex", "not-an-email")[0]

    ok, _, resolved = validate_folder_path(str(tmp_path))
    assert ok and resolved == tmp_path.resolve()
    assert not validate_folder_path(str(tmp_path / "does-not-exist"))[0]


def test_flask_host_and_csrf_protection():
    flask_app = app_module.create_app(port=5050)
    client = flask_app.test_client()

    # Forbidden Host header
    resp = client.get("/", headers={"Host": "attacker.example:5050"})
    assert resp.status_code == 403

    # Valid GET sets CSRF meta tag
    resp = client.get("/", headers={"Host": "127.0.0.1:5050"})
    assert resp.status_code == 200
    m = re.search(r'<meta name="csrf-token" content="([^"]+)"', resp.text)
    assert m is not None
    csrf = m.group(1)

    # POST without CSRF token -> 403
    resp_no_csrf = client.post(
        "/api/folder/inspect",
        json={"path": "."},
        headers={"Host": "127.0.0.1:5050"},
    )
    assert resp_no_csrf.status_code == 403

    # POST with valid CSRF token -> passes CSRF check
    resp_ok = client.post(
        "/api/folder/inspect",
        json={"path": ""},
        headers={"Host": "127.0.0.1:5050", "X-CSRF-Token": csrf},
    )
    assert resp_ok.status_code == 400  # 400 from empty path validator, not 403
