"""GitHub CLI (gh) wrappers. Never stores or handles tokens directly."""

from __future__ import annotations

import json
from typing import Tuple

from core.runner import run_cmd
from core.security import validate_full_repo_name, validate_repo_name


def check_gh_repo_exists(repo_name: str) -> Tuple[bool, bool, str, list]:
    """Check if a repository with repo_name already exists on the signed-in GitHub account.

    Returns (check_ok, exists, url_or_error, commands).
    """
    ok, err = validate_repo_name(repo_name)
    if not ok:
        return False, False, err, []

    res = run_cmd(["gh", "repo", "view", repo_name.strip(), "--json", "name,url"])
    commands = [res.command]

    if res.ok:
        url = ""
        try:
            data = json.loads(res.stdout)
            url = data.get("url", "")
        except json.JSONDecodeError:
            pass
        return True, True, url, commands

    # If gh says "Could not resolve to a Repository" / "not found", it doesn't exist
    low = res.stderr.lower()
    if "not found" in low or "could not resolve to a repository" in low or "404" in low:
        return True, False, "", commands

    # Any other error (e.g. not logged in, network offline)
    return False, False, res.stderr or "Could not check GitHub repository availability.", commands


def _validate_gh_name_with_owner(full_name: str) -> Tuple[bool, str]:
    """Validate owner/repo format for GitHub CLI commands."""
    return validate_full_repo_name(full_name)


def list_my_repos(limit: int = 30) -> dict:
    """List repositories for the signed-in GitHub account via gh."""
    safe_limit = max(1, min(int(limit), 100))
    res = run_cmd(
        [
            "gh",
            "repo",
            "list",
            "--limit",
            str(safe_limit),
            "--json",
            "name,nameWithOwner,visibility,url,updatedAt,isPrivate",
        ],
        timeout=60,
    )
    if not res.ok:
        return {
            "ok": False,
            "error": res.stderr or "Could not list GitHub repositories. Make sure you are signed in with `gh auth login`.",
            "repos": [],
            "commands": [res.command],
        }

    try:
        repos = json.loads(res.stdout or "[]")
    except json.JSONDecodeError:
        repos = []

    return {"ok": True, "repos": repos, "commands": [res.command]}


def change_repo_visibility(name_with_owner: str, visibility: str) -> dict:
    """Change a GitHub repository's visibility between 'public' and 'private'."""
    ok, err = _validate_gh_name_with_owner(name_with_owner)
    if not ok:
        return {"ok": False, "error": err, "commands": []}

    vis = (visibility or "").strip().lower()
    if vis not in {"public", "private"}:
        return {"ok": False, "error": "Visibility must be 'public' or 'private'.", "commands": []}

    res = run_cmd(
        [
            "gh",
            "repo",
            "edit",
            name_with_owner.strip(),
            "--visibility",
            vis,
            "--accept-visibility-change-consequences",
        ],
        timeout=60,
    )
    if not res.ok:
        return {
            "ok": False,
            "error": res.stderr or "Failed to change repository visibility.",
            "commands": [res.command],
        }
    return {"ok": True, "visibility": vis, "commands": [res.command]}


def delete_gh_repo(name_with_owner: str) -> dict:
    """Delete a GitHub repository via gh repo delete."""
    ok, err = _validate_gh_name_with_owner(name_with_owner)
    if not ok:
        return {"ok": False, "error": err, "commands": []}

    res = run_cmd(
        ["gh", "repo", "delete", name_with_owner.strip(), "--yes"],
        timeout=60,
    )
    if not res.ok:
        return {
            "ok": False,
            "error": res.stderr or "Failed to delete repository. You may need `gh auth refresh -s delete_repo`.",
            "commands": [res.command],
        }
    return {"ok": True, "commands": [res.command]}
