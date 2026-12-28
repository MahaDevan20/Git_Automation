"""Environment and setup checks for Git, GitHub CLI (gh), and Git identity."""

from __future__ import annotations

import platform
import re
from typing import Dict, List

from core.runner import run_cmd
from core.security import validate_git_identity


def _install_hints(tool: str) -> Dict[str, str]:
    sys_name = platform.system().lower()
    if tool == "git":
        return {
            "current_os": sys_name,
            "windows": "Run `winget install --id Git.Git -e` in PowerShell or download from https://git-scm.com/download/win",
            "macos": "Run `brew install git` or `xcode-select --install` in Terminal.",
            "linux": "Run `sudo apt install git` (Ubuntu/Debian) or `sudo dnf install git` (Fedora).",
        }
    return {
        "current_os": sys_name,
        "windows": "Run `winget install --id GitHub.cli -e` in PowerShell or download from https://cli.github.com/",
        "macos": "Run `brew install gh` in Terminal.",
        "linux": "Install via your package manager or see https://github.com/cli/cli/blob/trunk/docs/install_linux.md",
    }


def check_setup() -> dict:
    """Inspect git, gh, gh auth status, and git user.name / user.email."""
    commands: List[str] = []

    # 1. Git installed
    git_res = run_cmd(["git", "--version"])
    commands.append(git_res.command)
    git_installed = git_res.ok
    git_version = git_res.stdout if git_installed else ""

    # 2. GitHub CLI (gh) installed
    gh_res = run_cmd(["gh", "--version"])
    commands.append(gh_res.command)
    gh_installed = gh_res.ok
    gh_version = gh_res.stdout.splitlines()[0] if gh_installed and gh_res.stdout else ""

    # 3. GitHub CLI login status
    gh_logged_in = False
    gh_user = ""
    gh_auth_detail = ""
    if gh_installed:
        auth_res = run_cmd(["gh", "auth", "status"])
        commands.append(auth_res.command)
        combined = "\n".join(part for part in (auth_res.stdout, auth_res.stderr) if part)
        gh_logged_in = auth_res.ok
        gh_auth_detail = combined
        match = re.search(r"Logged in to [^\s]+ account ([^\s(]+)", combined)
        if match:
            gh_user = match.group(1)

    # 4. Git user.name & user.email
    git_name = ""
    git_email = ""
    if git_installed:
        name_res = run_cmd(["git", "config", "--global", "user.name"])
        commands.append(name_res.command)
        if name_res.ok:
            git_name = name_res.stdout

        email_res = run_cmd(["git", "config", "--global", "user.email"])
        commands.append(email_res.command)
        if email_res.ok:
            git_email = email_res.stdout

    issues = []
    if not git_installed:
        issues.append({
            "id": "git_missing",
            "title": "Git is not installed",
            "fix": _install_hints("git"),
        })
    if not gh_installed:
        issues.append({
            "id": "gh_missing",
            "title": "GitHub CLI (gh) is not installed",
            "fix": _install_hints("gh"),
        })
    elif not gh_logged_in:
        issues.append({
            "id": "gh_auth",
            "title": "Not signed in to GitHub CLI",
            "fix": {
                "command": "gh auth login",
                "instructions": "Open your terminal and run `gh auth login`, then follow the browser sign-in prompts. Refresh this check once done.",
            },
        })
    if git_installed and (not git_name or not git_email):
        issues.append({
            "id": "git_identity",
            "title": "Git user name or email is missing",
            "fix": {
                "instructions": "Set your name and email below so Git can record who made each commit.",
            },
        })

    ready = git_installed and gh_installed and gh_logged_in and bool(git_name) and bool(git_email)

    return {
        "ready": ready,
        "git": {"installed": git_installed, "version": git_version},
        "gh": {
            "installed": gh_installed,
            "version": gh_version,
            "logged_in": gh_logged_in,
            "user": gh_user,
            "detail": gh_auth_detail,
        },
        "identity": {"name": git_name, "email": git_email},
        "issues": issues,
        "commands": commands,
    }


def set_git_identity(name: str, email: str) -> dict:
    """Configure global git user.name and user.email."""
    ok, err = validate_git_identity(name, email)
    if not ok:
        return {"ok": False, "error": err, "commands": []}

    clean_name = name.strip()
    clean_email = email.strip()

    r1 = run_cmd(["git", "config", "--global", "user.name", clean_name])
    r2 = run_cmd(["git", "config", "--global", "user.email", clean_email])
    commands = [r1.command, r2.command]

    if not r1.ok or not r2.ok:
        return {
            "ok": False,
            "error": r1.stderr or r2.stderr or "Failed to update Git identity.",
            "commands": commands,
        }
    return {
        "ok": True,
        "name": clean_name,
        "email": clean_email,
        "commands": commands,
    }
