"""Git Helper local Flask web application."""

from __future__ import annotations

from flask import Flask, jsonify, render_template, request, session

import config
from core import account
from core.folder_picker import pick_folder_native
from core.git_ops import (
    abort_merge,
    clone_repository,
    commit_changes,
    create_branch,
    create_repository,
    delete_branch,
    get_commit_history,
    get_file_diff,
    get_repo_status,
    inspect_folder_repo_state,
    list_branches,
    merge_branch,
    pull_changes,
    push_changes,
    stage_files,
    switch_branch,
    unstage_files,
    write_readme_file,
)
from core.gitignore_builder import apply_gitignore, preview_gitignore
from core.safety_scanner import scan_folder_for_commit
from core.security import get_or_create_csrf_token, is_allowed_host, verify_csrf_token
from core.setup_check import check_setup, set_git_identity

_CONFIRMATION_FLAGS = ("needs_file_confirmation", "needs_warning_confirmation")
_WARNING_FLAGS = ("needs_warning_confirmation",)


def create_app(port: int = config.DEFAULT_PORT) -> Flask:
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=config.SECRET_KEY,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
        APP_PORT=port,
    )

    @app.before_request
    def _security_checks():
        if not is_allowed_host(request.host, app.config["APP_PORT"]):
            return jsonify({"ok": False, "error": "Forbidden host header."}), 403

        if request.method in {"POST", "PUT", "DELETE", "PATCH"}:
            token = request.headers.get("X-CSRF-Token")
            if not verify_csrf_token(session, token):
                return jsonify({"ok": False, "error": "Invalid or missing CSRF token."}), 403
        return None

    @app.after_request
    def _no_cache(response):
        response.headers["Cache-Control"] = "no-store"
        return response

    def _body() -> dict:
        """Return the JSON request body as a dict."""
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    def _int(value, default: int) -> int:
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    def _respond(result: dict, ok_flags: tuple[str, ...] = ()):
        """Return 200 for success or confirmation requests, 400 for errors."""
        ok = bool(result.get("ok")) or any(result.get(flag) for flag in ok_flags)
        return jsonify(result), (200 if ok else 400)

    def _post(path: str):
        """Register a POST-only JSON API route."""
        def decorator(view):
            app.add_url_rule(path, view.__name__, view, methods=["POST"])
            return view

        return decorator

    @app.route("/", methods=["GET"])
    def index():
        token = get_or_create_csrf_token(session)
        return render_template("index.html", csrf_token=token)

    @app.route("/api/setup", methods=["GET"])
    def api_setup():
        return jsonify(check_setup())

    @_post("/api/setup/identity")
    def api_setup_identity():
        data = _body()
        return _respond(set_git_identity(data.get("name", ""), data.get("email", "")))

    @_post("/api/folder/pick")
    def api_folder_pick():
        return _respond(pick_folder_native())

    @_post("/api/folder/inspect")
    def api_folder_inspect():
        return _respond(inspect_folder_repo_state(_body().get("path", "")))

    @_post("/api/gitignore/preview")
    def api_gitignore_preview():
        data = _body()
        result = preview_gitignore(
            data.get("path", ""),
            data.get("query", ""),
            data.get("extra_templates") or [],
        )
        return _respond(result)

    @_post("/api/gitignore/apply")
    def api_gitignore_apply():
        data = _body()
        return _respond(apply_gitignore(data.get("path", ""), data.get("content", "")))

    @_post("/api/repo/scan")
    def api_repo_scan():
        return _respond(scan_folder_for_commit(_body().get("path", "")))

    @_post("/api/repo/create")
    def api_repo_create():
        data = _body()
        result = create_repository(
            folder_str=data.get("path", ""),
            repo_name=data.get("repo_name", ""),
            branch_name=data.get("branch_name", "main"),
            commit_message=data.get("commit_message", "Initial commit"),
            visibility=data.get("visibility", "private"),
            confirm_files=bool(data.get("confirm_files", False)),
            confirm_warnings=bool(data.get("confirm_warnings", False)),
        )
        return _respond(result, _CONFIRMATION_FLAGS)

    # Daily work routes
    @_post("/api/daily/status")
    def api_daily_status():
        return _respond(get_repo_status(_body().get("path", "")))

    @_post("/api/daily/diff")
    def api_daily_diff():
        data = _body()
        result = get_file_diff(
            data.get("path", ""),
            data.get("file", ""),
            bool(data.get("staged", False)),
        )
        return _respond(result)

    @_post("/api/daily/stage")
    def api_daily_stage():
        data = _body()
        result = stage_files(
            data.get("path", ""),
            data.get("files"),
            bool(data.get("stage_all", False)),
        )
        return _respond(result)

    @_post("/api/daily/unstage")
    def api_daily_unstage():
        data = _body()
        result = unstage_files(
            data.get("path", ""),
            data.get("files"),
            bool(data.get("unstage_all", False)),
        )
        return _respond(result)

    @_post("/api/daily/commit")
    def api_daily_commit():
        data = _body()
        result = commit_changes(
            data.get("path", ""),
            data.get("message", ""),
            bool(data.get("confirm_warnings", False)),
            bool(data.get("amend", False)),
            bool(data.get("no_verify", False)),
        )
        return _respond(result, _WARNING_FLAGS)

    @_post("/api/daily/push")
    def api_daily_push():
        return _respond(push_changes(_body().get("path", "")))

    @_post("/api/daily/pull")
    def api_daily_pull():
        return _respond(pull_changes(_body().get("path", "")))

    @_post("/api/daily/history")
    def api_daily_history():
        data = _body()
        result = get_commit_history(data.get("path", ""), _int(data.get("limit"), 20))
        return _respond(result)

    # Branch and clone routes
    @_post("/api/branches/list")
    def api_branches_list():
        return _respond(list_branches(_body().get("path", "")))

    @_post("/api/branches/create")
    def api_branches_create():
        data = _body()
        result = create_branch(
            data.get("path", ""),
            data.get("branch", ""),
            bool(data.get("switch", True)),
            data.get("base_ref", ""),
        )
        return _respond(result)

    @_post("/api/branches/switch")
    def api_branches_switch():
        data = _body()
        return _respond(switch_branch(data.get("path", ""), data.get("branch", "")))

    @_post("/api/branches/merge")
    def api_branches_merge():
        data = _body()
        return _respond(merge_branch(data.get("path", ""), data.get("branch", "")))

    @_post("/api/branches/abort-merge")
    def api_branches_abort_merge():
        return _respond(abort_merge(_body().get("path", "")))

    @_post("/api/branches/delete")
    def api_branches_delete():
        data = _body()
        result = delete_branch(
            data.get("path", ""),
            data.get("branch", ""),
            bool(data.get("force", False)),
        )
        return _respond(result)

    @_post("/api/repo/clone")
    def api_repo_clone():
        data = _body()
        result = clone_repository(
            data.get("source", ""),
            data.get("parent_path", ""),
            data.get("target_name", ""),
        )
        return _respond(result)

    @_post("/api/repo/readme")
    def api_repo_readme():
        data = _body()
        result = write_readme_file(
            data.get("path", ""),
            data.get("content", ""),
            bool(data.get("overwrite", False)),
        )
        return _respond(result)

    # Account, repository list, and branch overview routes
    @app.route("/api/me", methods=["GET"])
    def api_me():
        return jsonify(account.who())

    @_post("/api/login")
    def api_login():
        return _respond(account.login())

    @_post("/api/logout")
    def api_logout():
        return _respond(account.logout(str(_body().get("user") or "")))

    @_post("/api/repos")
    def api_repos():
        return _respond(account.repos())

    @_post("/api/repos/change")
    def api_repos_change():
        data = _body()
        result = account.change_repo(
            str(data.get("name") or ""),
            str(data.get("action") or ""),
        )
        return _respond(result)

    @_post("/api/branchmap")
    def api_branchmap():
        return _respond(account.branch_map(_body().get("path", "")))

    return app


if __name__ == "__main__":
    application = create_app(config.DEFAULT_PORT)
    print(f"Git Helper running at http://{config.HOST}:{config.DEFAULT_PORT}")
    application.run(host=config.HOST, port=config.DEFAULT_PORT, debug=False)
