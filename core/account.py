"""GitHub sign-in/out, repository listing, and branch overview."""

from __future__ import annotations

import json
import re
import subprocess
import threading
from typing import List

from core.runner import CommandResult, run_cmd
from core.security import validate_folder_path, validate_full_repo_name

_GH_HOST = "github.com"
_DEVICE_CODE_RE = re.compile(r"\b[A-Z0-9]{4}-[A-Z0-9]{4}\b")

_login_process: subprocess.Popen | None = None


def _result(res: CommandResult, **extra) -> dict:
    """Build a standard response from a command result."""
    out = {"ok": res.ok, "error": "" if res.ok else res.stderr, "commands": [res.command]}
    out.update(extra)
    return out


def who() -> dict:
    """Return the signed-in GitHub user name, or an empty string."""
    res = run_cmd(["gh", "api", "user", "--jq", ".login"])
    if res.ok:
        run_cmd(["gh", "auth", "setup-git"])
    return {"ok": True, "user": res.stdout if res.ok else ""}


def login() -> dict:
    """Start GitHub device sign-in and return the one-time code."""
    global _login_process
    if _login_process and _login_process.poll() is None:
        _login_process.kill()
    try:
        proc = subprocess.Popen(
            [
                "gh",
                "auth",
                "login",
                "--hostname",
                _GH_HOST,
                "--git-protocol",
                "https",
                "--web",
                "--scopes",
                "delete_repo",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
    except FileNotFoundError:
        return {"ok": False, "error": "Please install the GitHub CLI (gh) first."}

    _login_process = proc
    output: List[str] = []
    for line in proc.stdout:
        output.append(line)
        match = _DEVICE_CODE_RE.search(line)
        if match:
            # Keep reading the pipe so the sign-in process can finish.
            threading.Thread(target=proc.stdout.read, daemon=True).start()
            return {
                "ok": True,
                "code": match.group(0),
                "url": "https://github.com/login/device",
            }
    return {"ok": False, "error": "".join(output) or "Sign-in did not start."}


def logout(user: str) -> dict:
    """Sign out the given GitHub user from the CLI."""
    return _result(run_cmd(["gh", "auth", "logout", "--hostname", _GH_HOST, "--user", user]))


def repos() -> dict:
    """List repositories of the signed-in GitHub account."""
    res = run_cmd(
        [
            "gh",
            "repo",
            "list",
            "--limit",
            "100",
            "--json",
            "nameWithOwner,visibility,isPrivate,url",
        ]
    )
    if not res.ok:
        return _result(res, repos=[])
    try:
        items = json.loads(res.stdout or "[]")
    except json.JSONDecodeError:
        items = []
    return _result(res, repos=items)


def change_repo(name: str, action: str) -> dict:
    """Change repository visibility or delete a repository."""
    ok, _ = validate_full_repo_name(name)
    if not ok:
        return {"ok": False, "error": "That project name is not valid."}
    target = name.strip()
    if action == "delete":
        return _result(run_cmd(["gh", "repo", "delete", target, "--yes"]))
    if action in ("public", "private"):
        return _result(
            run_cmd(
                [
                    "gh",
                    "repo",
                    "edit",
                    target,
                    "--visibility",
                    action,
                    "--accept-visibility-change-consequences",
                ]
            )
        )
    return {"ok": False, "error": "Unknown action."}


def branch_map(path: str) -> dict:
    """Return the main branch, current branch, and branch overview for a repo."""
    ok, err, folder = validate_folder_path(path)
    if not ok or folder is None:
        return {"ok": False, "error": err}
    if not (folder / ".git").exists():
        return {"ok": False, "error": "Put this folder on GitHub first."}

    def git(*args: str) -> str:
        return run_cmd(["git", *args], cwd=str(folder)).stdout

    names = [n for n in git("branch", "--format=%(refname:short)").split() if n]
    main = next((n for n in ("main", "master") if n in names), names[0] if names else "")

    branches = []
    for name in names:
        if name == main:
            continue
        count = git("rev-list", "--count", f"{main}..{name}")
        branches.append({"name": name, "ahead": int(count) if count.isdigit() else 0})

    return {
        "ok": True,
        "main": main,
        "current": git("branch", "--show-current"),
        "merging": (folder / ".git" / "MERGE_HEAD").exists(),
        "branches": branches,
    }
