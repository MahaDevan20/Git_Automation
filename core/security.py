"""Security helpers: Host header validation, CSRF protection, and input validators."""

from __future__ import annotations

import hmac
import re
import secrets
from pathlib import Path
from typing import Tuple


_BRANCH_FORBIDDEN_RE = re.compile(r"[\s~^:?*\[\]\\]|@{|\.\.|//")
_REPO_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")


def is_allowed_host(host_header: str, port: int) -> bool:
    """Allow only local loopback Host headers matching the server port."""
    if not host_header:
        return False
    host = host_header.strip().lower()
    allowed = {
        f"127.0.0.1:{port}",
        f"localhost:{port}",
        "127.0.0.1",
        "localhost",
    }
    return host in allowed


def get_or_create_csrf_token(session_obj: dict) -> str:
    """Retrieve or generate a per-session CSRF token."""
    token = session_obj.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session_obj["csrf_token"] = token
    return token


def verify_csrf_token(session_obj: dict, provided_token: str | None) -> bool:
    """Constant-time comparison of the session CSRF token and provided token."""
    expected = session_obj.get("csrf_token")
    if not expected or not provided_token:
        return False
    return hmac.compare_digest(str(expected), str(provided_token))


def validate_folder_path(raw_path: str) -> Tuple[bool, str, Path | None]:
    """Validate that raw_path is an existing directory."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        return False, "Folder path cannot be empty.", None
    cleaned = raw_path.strip()
    if "\x00" in cleaned:
        return False, "Folder path contains invalid null characters.", None
    try:
        resolved = Path(cleaned).expanduser().resolve()
    except OSError as exc:
        return False, f"Invalid folder path: {exc}", None
    if not resolved.exists():
        return False, f"Folder does not exist: {resolved}", None
    if not resolved.is_dir():
        return False, f"Path is not a directory: {resolved}", None
    return True, "", resolved


def validate_branch_name(name: str) -> Tuple[bool, str]:
    """Validate a Git branch name against standard Git ref rules."""
    if not isinstance(name, str) or not name.strip():
        return False, "Branch name cannot be empty."
    b = name.strip()
    if len(b) > 120:
        return False, "Branch name is too long (max 120 characters)."
    if b.startswith("-") or b.startswith(".") or b.endswith(".") or b.endswith("/"):
        return False, "Branch name cannot start with '-' or '.' or end with '.' or '/'."
    if b.endswith(".lock") or "/." in b:
        return False, "Branch name cannot contain '/.' or end with '.lock'."
    if _BRANCH_FORBIDDEN_RE.search(b):
        return False, "Branch name contains invalid characters or sequences (spaces, .., ~, ^, :, ?, *, [, \\)."
    return True, ""


def validate_repo_name(name: str) -> Tuple[bool, str]:
    """Validate a GitHub repository name."""
    if not isinstance(name, str) or not name.strip():
        return False, "Repository name cannot be empty."
    r = name.strip()
    if r in {".", ".."}:
        return False, "Repository name cannot be '.' or '..'."
    if not _REPO_NAME_RE.match(r):
        return False, "Repository name may only contain letters, numbers, '.', '-', and '_' (max 100 chars)."
    return True, ""


def validate_full_repo_name(full_name: str) -> Tuple[bool, str]:
    """Validate an 'owner/repo' GitHub repository name."""
    if not isinstance(full_name, str) or not full_name.strip():
        return False, "Repository name cannot be empty."
    clean = full_name.strip()
    if clean.startswith("-") or any(ch.isspace() for ch in clean) or "\x00" in clean:
        return False, "Invalid repository name."
    parts = clean.split("/")
    if len(parts) != 2 or not parts[0] or not parts[1]:
        return False, "Repository must be in 'owner/repo' format."
    for part in parts:
        ok, err = validate_repo_name(part)
        if not ok:
            return False, err
    return True, ""


def validate_git_identity(name: str, email: str) -> Tuple[bool, str]:
    """Validate git user.name and user.email inputs."""
    if not isinstance(name, str) or not name.strip():
        return False, "Git user name cannot be empty."
    if not isinstance(email, str) or not email.strip():
        return False, "Git user email cannot be empty."
    if any(ch in name for ch in ("\n", "\r", "\x00")) or any(ch in email for ch in ("\n", "\r", "\x00")):
        return False, "Name and email cannot contain newlines or null characters."
    if "@" not in email or "." not in email.split("@")[-1]:
        return False, "Please enter a valid email address."
    return True, ""


_CLONE_HTTPS_RE = re.compile(r"^https://[A-Za-z0-9._-]+(/[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=-]+)+$")
_CLONE_SSH_RE = re.compile(r"^git@[A-Za-z0-9._-]+:[A-Za-z0-9._/-]+(?:\.git)?$")
_GH_SLUG_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")


def validate_clone_source(source: str) -> Tuple[bool, str, str]:
    """Validate a Git clone URL or GitHub owner/repo slug.

    Returns (ok, error_message, kind) where kind is 'url' or 'gh_slug'.
    """
    if not isinstance(source, str) or not source.strip():
        return False, "Repository URL or owner/repo cannot be empty.", ""
    s = source.strip()
    if s.startswith("-") or any(ch.isspace() for ch in s) or "\x00" in s:
        return False, "Invalid repository URL or slug.", ""
    if _CLONE_HTTPS_RE.match(s) or _CLONE_SSH_RE.match(s):
        return True, "", "url"
    if _GH_SLUG_RE.match(s):
        return True, "", "gh_slug"
    return False, "Enter a valid https://..., git@..., or owner/repo repository reference.", ""
