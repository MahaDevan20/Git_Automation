"""Git Helper — Local Flask Web Application (Phase 1)."""

from __future__ import annotations

from flask import Flask, jsonify, render_template, request, session

import config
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
)
from core.gitignore_builder import apply_gitignore, preview_gitignore
from core.safety_scanner import scan_folder_for_commit
from core.security import (
    get_or_create_csrf_token,
    is_allowed_host,
    verify_csrf_token,
)
from core.setup_check import check_setup, set_git_identity


def create_app(port: int = config.DEFAULT_PORT) -> Flask:
    app = Flask(__name__)
    app.config["SECRET_KEY"] = config.SECRET_KEY
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Strict"
    app.config["APP_PORT"] = port

    @app.before_request
    def _security_checks():
        if not is_allowed_host(request.host, app.config["APP_PORT"]):
            return jsonify({"ok": False, "error": "Forbidden host header."}), 403

        if request.method in {"POST", "PUT", "DELETE", "PATCH"}:
            token = request.headers.get("X-CSRF-Token")
            if not verify_csrf_token(session, token):
                return jsonify({"ok": False, "error": "Invalid or missing CSRF token."}), 403
        return None

    @app.route("/", methods=["GET"])
    def index():
        token = get_or_create_csrf_token(session)
        return render_template("index.html", csrf_token=token)

    @app.route("/api/setup", methods=["GET"])
    def api_setup():
        return jsonify(check_setup())

    @app.route("/api/setup/identity", methods=["POST"])
    def api_setup_identity():
        data = request.get_json(silent=True) or {}
        res = set_git_identity(data.get("name", ""), data.get("email", ""))
        status = 200 if res["ok"] else 400
        return jsonify(res), status

    @app.route("/api/folder/pick", methods=["POST"])
    def api_folder_pick():
        res = pick_folder_native()
        status = 200 if res["ok"] else 400
        return jsonify(res), status

    @app.route("/api/folder/inspect", methods=["POST"])
    def api_folder_inspect():
        data = request.get_json(silent=True) or {}
        res = inspect_folder_repo_state(data.get("path", ""))
        status = 200 if res["ok"] else 400
        return jsonify(res), status

    @app.route("/api/gitignore/preview", methods=["POST"])
    def api_gitignore_preview():
        data = request.get_json(silent=True) or {}
        res = preview_gitignore(
            data.get("path", ""),
            data.get("query", ""),
            data.get("extra_templates", []),
        )
        status = 200 if res["ok"] else 400
        return jsonify(res), status

    @app.route("/api/gitignore/apply", methods=["POST"])
    def api_gitignore_apply():
        data = request.get_json(silent=True) or {}
        res = apply_gitignore(data.get("path", ""), data.get("content", ""))
        status = 200 if res["ok"] else 400
        return jsonify(res), status

    @app.route("/api/repo/scan", methods=["POST"])
    def api_repo_scan():
        data = request.get_json(silent=True) or {}
        res = scan_folder_for_commit(data.get("path", ""))
        status = 200 if res["ok"] else 400
        return jsonify(res), status

    @app.route("/api/repo/create", methods=["POST"])
    def api_repo_create():
        data = request.get_json(silent=True) or {}
        res = create_repository(
            folder_str=data.get("path", ""),
            repo_name=data.get("repo_name", ""),
            branch_name=data.get("branch_name", "main"),
            commit_message=data.get("commit_message", "Initial commit"),
            visibility=data.get("visibility", "private"),
            confirm_files=bool(data.get("confirm_files", False)),
            confirm_warnings=bool(data.get("confirm_warnings", False)),
        )
        status = 200 if res["ok"] or res.get("needs_file_confirmation") or res.get("needs_warning_confirmation") else 400
        return jsonify(res), status

    # Phase 2: Daily Work routes
    @app.route("/api/daily/status", methods=["POST"])
    def api_daily_status():
        data = request.get_json(silent=True) or {}
        res = get_repo_status(data.get("path", ""))
        return jsonify(res), (200 if res["ok"] else 400)

    @app.route("/api/daily/diff", methods=["POST"])
    def api_daily_diff():
        data = request.get_json(silent=True) or {}
        res = get_file_diff(data.get("path", ""), data.get("file", ""), bool(data.get("staged", False)))
        return jsonify(res), (200 if res["ok"] else 400)

    @app.route("/api/daily/stage", methods=["POST"])
    def api_daily_stage():
        data = request.get_json(silent=True) or {}
        res = stage_files(data.get("path", ""), data.get("files"), bool(data.get("stage_all", False)))
        return jsonify(res), (200 if res["ok"] else 400)

    @app.route("/api/daily/unstage", methods=["POST"])
    def api_daily_unstage():
        data = request.get_json(silent=True) or {}
        res = unstage_files(data.get("path", ""), data.get("files"), bool(data.get("unstage_all", False)))
        return jsonify(res), (200 if res["ok"] else 400)

    @app.route("/api/daily/commit", methods=["POST"])
    def api_daily_commit():
        data = request.get_json(silent=True) or {}
        res = commit_changes(
            data.get("path", ""),
            data.get("message", ""),
            bool(data.get("confirm_warnings", False)),
            bool(data.get("amend", False)),
            bool(data.get("no_verify", False)),
        )
        status = 200 if res["ok"] or res.get("needs_warning_confirmation") else 400
        return jsonify(res), status

    @app.route("/api/daily/push", methods=["POST"])
    def api_daily_push():
        data = request.get_json(silent=True) or {}
        res = push_changes(data.get("path", ""))
        return jsonify(res), (200 if res["ok"] else 400)

    @app.route("/api/daily/pull", methods=["POST"])
    def api_daily_pull():
        data = request.get_json(silent=True) or {}
        res = pull_changes(data.get("path", ""))
        return jsonify(res), (200 if res["ok"] else 400)

    @app.route("/api/daily/history", methods=["POST"])
    def api_daily_history():
        data = request.get_json(silent=True) or {}
        res = get_commit_history(data.get("path", ""), int(data.get("limit", 20)))
        return jsonify(res), (200 if res["ok"] else 400)

    # Phase 3: Branches & Clone routes
    @app.route("/api/branches/list", methods=["POST"])
    def api_branches_list():
        data = request.get_json(silent=True) or {}
        res = list_branches(data.get("path", ""))
        return jsonify(res), (200 if res["ok"] else 400)

    @app.route("/api/branches/create", methods=["POST"])
    def api_branches_create():
        data = request.get_json(silent=True) or {}
        res = create_branch(
            data.get("path", ""),
            data.get("branch", ""),
            bool(data.get("switch", True)),
            data.get("base_ref", ""),
        )
        return jsonify(res), (200 if res["ok"] else 400)

    @app.route("/api/branches/switch", methods=["POST"])
    def api_branches_switch():
        data = request.get_json(silent=True) or {}
        res = switch_branch(data.get("path", ""), data.get("branch", ""))
        return jsonify(res), (200 if res["ok"] else 400)

    @app.route("/api/branches/merge", methods=["POST"])
    def api_branches_merge():
        data = request.get_json(silent=True) or {}
        res = merge_branch(data.get("path", ""), data.get("branch", ""))
        return jsonify(res), (200 if res["ok"] else 400)

    @app.route("/api/branches/abort-merge", methods=["POST"])
    def api_branches_abort_merge():
        data = request.get_json(silent=True) or {}
        res = abort_merge(data.get("path", ""))
        return jsonify(res), (200 if res["ok"] else 400)

    @app.route("/api/branches/delete", methods=["POST"])
    def api_branches_delete():
        data = request.get_json(silent=True) or {}
        res = delete_branch(data.get("path", ""), data.get("branch", ""), bool(data.get("force", False)))
        return jsonify(res), (200 if res["ok"] else 400)

    @app.route("/api/repo/clone", methods=["POST"])
    def api_repo_clone():
        data = request.get_json(silent=True) or {}
        res = clone_repository(
            data.get("source", ""),
            data.get("parent_path", ""),
            data.get("target_name", ""),
        )
        return jsonify(res), (200 if res["ok"] else 400)

    return app


if __name__ == "__main__":
    application = create_app(config.DEFAULT_PORT)
    print(f"Git Helper running at http://{config.HOST}:{config.DEFAULT_PORT}")
    application.run(host=config.HOST, port=config.DEFAULT_PORT, debug=False)
