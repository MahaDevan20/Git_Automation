"""Pre-commit and pre-push safety scanner for secrets and large files."""

from __future__ import annotations

import fnmatch
import os
import re
from pathlib import Path
from typing import List, Tuple

import config
from core.runner import run_cmd
from core.security import validate_folder_path

_COMPILED_PATTERNS = [
    (label, re.compile(pattern)) for label, pattern in config.SECRET_CONTENT_PATTERNS
]


def _load_gitignore_patterns(folder: Path) -> List[str]:
    gi = folder / ".gitignore"
    if not gi.exists():
        return []
    patterns = []
    for line in gi.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("!"):
            continue
        patterns.append(s)
    return patterns


def _is_ignored_rel(rel_posix: str, patterns: List[str]) -> bool:
    parts = rel_posix.split("/")
    name = parts[-1]
    for pat in patterns:
        clean = pat.lstrip("/")
        if clean.endswith("/"):
            dir_pat = clean.rstrip("/")
            if any(fnmatch.fnmatch(p, dir_pat) for p in parts[:-1]):
                return True
        else:
            if fnmatch.fnmatch(rel_posix, clean) or fnmatch.fnmatch(name, clean):
                return True
    return False


def collect_files_to_include(folder: Path) -> Tuple[List[str], List[str]]:
    """Return (relative_posix_paths, commands_run) of files that will be included in the commit."""
    if (folder / ".git").exists():
        res = run_cmd(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
            cwd=str(folder),
        )
        if res.ok:
            files = [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
            return sorted(set(files)), [res.command]

    # Pre-init fallback: walk folder while respecting .gitignore
    patterns = _load_gitignore_patterns(folder)
    included: List[str] = []
    for root, dirs, filenames in os.walk(folder):
        # Never include .git directory
        dirs[:] = [d for d in dirs if d != ".git"]
        rel_dir = Path(root).relative_to(folder).as_posix()
        # Prune ignored directories
        kept_dirs = []
        for d in dirs:
            d_rel = f"{rel_dir}/{d}" if rel_dir != "." else d
            if not _is_ignored_rel(d_rel + "/dummy", patterns):
                kept_dirs.append(d)
        dirs[:] = kept_dirs

        for fname in filenames:
            rel_path = f"{rel_dir}/{fname}" if rel_dir != "." else fname
            if not _is_ignored_rel(rel_path, patterns):
                included.append(rel_path)

    return sorted(included), []


def _large_file_entry(rel: str, size: int) -> dict | None:
    """Return a large-file warning or blocker entry, or None for a small file."""
    if size >= config.LARGE_FILE_BLOCK_BYTES:
        return {
            "file": rel,
            "size_mb": round(size / (1024 * 1024), 2),
            "severity": "blocker",
            "reason": "Exceeds GitHub's 100 MB file size limit.",
        }
    if size >= config.LARGE_FILE_WARN_BYTES:
        return {
            "file": rel,
            "size_mb": round(size / (1024 * 1024), 2),
            "severity": "warning",
            "reason": "Exceeds 50 MB (GitHub recommends keeping files under 50 MB).",
        }
    return None


def _secret_name_entry(fpath: Path, rel: str) -> dict | None:
    """Check a file by its name and extension for common secret files."""
    fname_lower = fpath.name.lower()
    ext_lower = fpath.suffix.lower()

    if fname_lower in config.SECRET_FILENAMES or fname_lower.startswith(".env."):
        if fname_lower in {".env.example", ".env.sample", ".env.template"}:
            return None
        return {
            "file": rel,
            "type": "Sensitive Filename",
            "detail": f"File '{fpath.name}' commonly holds secrets or credentials.",
        }
    if ext_lower in config.SECRET_EXTENSIONS:
        return {
            "file": rel,
            "type": "Key/Certificate File",
            "detail": f"Extension '{ext_lower}' is commonly a private key or certificate.",
        }
    return None


def _secret_content_entry(fpath: Path, rel: str, size: int) -> dict | None:
    """Scan a small text file for secret-like content."""
    if size > config.MAX_TEXT_SCAN_BYTES:
        return None
    try:
        raw = fpath.read_bytes()
    except OSError:
        return None
    if b"\x00" in raw[:4096]:
        return None  # Binary file
    text = raw.decode("utf-8", errors="replace")
    for label, regex in _COMPILED_PATTERNS:
        if regex.search(text):
            return {
                "file": rel,
                "type": label,
                "detail": f"Matched {label} pattern inside file.",
            }
    return None


def scan_folder_for_commit(folder_str: str) -> dict:
    """List files to be committed and scan them for secrets and large files."""
    valid, err, folder = validate_folder_path(folder_str)
    if not valid or folder is None:
        return {"ok": False, "error": err}

    files, commands = collect_files_to_include(folder)
    secrets_found: List[dict] = []
    large_files: List[dict] = []

    for rel in files:
        fpath = folder / rel
        if not fpath.is_file():
            continue
        try:
            size = fpath.stat().st_size
        except OSError:
            continue

        large = _large_file_entry(rel, size)
        if large:
            large_files.append(large)

        secret = _secret_name_entry(fpath, rel) or _secret_content_entry(fpath, rel, size)
        if secret:
            secrets_found.append(secret)

    has_blockers = any(item["severity"] == "blocker" for item in large_files)
    has_warnings = bool(secrets_found or large_files)

    return {
        "ok": True,
        "files": files,
        "total_files": len(files),
        "secrets_found": secrets_found,
        "large_files": large_files,
        "has_warnings": has_warnings,
        "has_blockers": has_blockers,
        "commands": commands,
    }
