"""Offline .gitignore builder using keyword matching and curated GitHub templates."""

from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path
from typing import Dict, List, Set, Tuple

from core.runner import run_cmd
from core.security import validate_folder_path

_TEMPLATES_PATH = Path(__file__).resolve().parent.parent / "templates_data" / "gitignore_templates.json"


def load_templates() -> Dict[str, dict]:
    """Load curated .gitignore templates from disk."""
    with _TEMPLATES_PATH.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return data.get("templates", {})


def detect_project_types(folder: Path) -> List[dict]:
    """Detect likely project types and OS/IDE artifacts in a folder."""
    suggestions: List[dict] = []
    seen: Set[str] = set()

    def add(key: str, reason: str) -> None:
        if key not in seen:
            seen.add(key)
            suggestions.append({"template": key, "reason": reason})

    checks = [
        ("python", ["pyproject.toml", "requirements.txt", "setup.py", "Pipfile", "manage.py"]),
        ("node", ["package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "tsconfig.json"]),
        ("java", ["pom.xml", "build.gradle", "build.gradle.kts"]),
        ("go", ["go.mod"]),
        ("rust", ["Cargo.toml"]),
        ("env", [".env", ".env.local", ".env.development"]),
        ("vscode", [".vscode"]),
        ("jetbrains", [".idea"]),
        ("macos", [".DS_Store"]),
        ("windows", ["Thumbs.db", "Desktop.ini"]),
    ]

    for key, markers in checks:
        for marker in markers:
            if (folder / marker).exists():
                add(key, f"Found {marker}")
                break

    if any(folder.glob("*.py")) and "python" not in seen:
        add("python", "Found .py files")
    if (any(folder.glob("*.csproj")) or any(folder.glob("*.sln"))) and "dotnet" not in seen:
        add("dotnet", "Found .NET project/solution file")
    if any(folder.glob("*.log")):
        add("logs", "Found .log files")

    return suggestions


def parse_gitignore_query(query_text: str, templates: Dict[str, dict]) -> Tuple[List[str], List[str]]:
    """Match keywords in query_text to templates; return (matched_template_keys, custom_rules)."""
    if not query_text or not query_text.strip():
        return [], []

    # Build keyword -> template key lookup
    keyword_map: Dict[str, str] = {}
    for key, meta in templates.items():
        keyword_map[key.lower()] = key
        for kw in meta.get("keywords", []):
            keyword_map[kw.lower()] = key

    tokens = [t.strip() for t in re.split(r"[,;\n]+|\s+", query_text.strip()) if t.strip()]
    matched_keys: List[str] = []
    custom_rules: List[str] = []

    for tok in tokens:
        low = tok.lower()
        if low in keyword_map:
            key = keyword_map[low]
            if key not in matched_keys:
                matched_keys.append(key)
        else:
            # Treat unrecognized tokens (e.g., *.bak, build/, secret.txt) as literal ignore patterns
            if tok not in custom_rules:
                custom_rules.append(tok)

    return matched_keys, custom_rules


def merge_gitignore_content(
    existing_text: str,
    selected_keys: List[str],
    custom_rules: List[str],
    templates: Dict[str, dict],
) -> Tuple[str, List[str]]:
    """Merge new rules into existing .gitignore text without duplicates.

    Returns (merged_content, all_active_rules).
    """
    existing_lines = existing_text.splitlines() if existing_text else []
    seen_rules: Set[str] = set()
    for line in existing_lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            seen_rules.add(stripped)

    output_lines: List[str] = list(existing_lines)
    added_any = False

    def append_section(header: str, rules: List[str]) -> None:
        nonlocal added_any
        to_add = []
        for r in rules:
            clean = r.strip()
            if clean and clean not in seen_rules:
                seen_rules.add(clean)
                to_add.append(clean)
        if to_add:
            if output_lines and output_lines[-1].strip() != "":
                output_lines.append("")
            output_lines.append(f"# {header}")
            output_lines.extend(to_add)
            added_any = True

    for key in selected_keys:
        meta = templates.get(key)
        if meta:
            append_section(meta.get("label", key), meta.get("rules", []))

    if custom_rules:
        append_section("Custom Rules", custom_rules)

    merged = "\n".join(output_lines)
    if merged and not merged.endswith("\n"):
        merged += "\n"

    all_rules = [
        ln.strip()
        for ln in merged.splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    return merged, all_rules


def find_tracked_conflicts(folder: Path, preview_content: str) -> Tuple[List[str], List[str]]:
    """Check if any already-tracked Git files match the proposed .gitignore rules.

    Returns (tracked_matching_files, commands_run).
    """
    if not (folder / ".git").exists():
        return [], []

    ls_res = run_cmd(["git", "ls-files"], cwd=str(folder))
    commands = [ls_res.command]
    if not ls_res.ok or not ls_res.stdout:
        return [], commands

    tracked = [line.strip() for line in ls_res.stdout.splitlines() if line.strip()]
    if not tracked:
        return [], commands

    # Ask git to list tracked files that match the proposed rules.
    conflicts: List[str] = []
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".gitignore", delete=False) as tf:
        tf.write(preview_content)
        temp_path = tf.name

    try:
        # git ls-files --cached --ignored --exclude-from=<temp> lists tracked files matching the ignore rules
        chk_res = run_cmd(
            ["git", "ls-files", "--cached", "--ignored", f"--exclude-from={temp_path}"],
            cwd=str(folder),
        )
        commands.append(chk_res.command)
        if chk_res.ok and chk_res.stdout:
            conflicts = [ln.strip() for ln in chk_res.stdout.splitlines() if ln.strip()]
    finally:
        try:
            Path(temp_path).unlink(missing_ok=True)
        except OSError:
            pass

    return conflicts, commands


def preview_gitignore(folder_str: str, query_text: str = "", extra_templates: List[str] | None = None) -> dict:
    """Build a .gitignore preview, detect project types, and check tracked-file conflicts."""
    valid, err, folder = validate_folder_path(folder_str)
    if not valid or folder is None:
        return {"ok": False, "error": err}

    templates = load_templates()
    detected = detect_project_types(folder)

    matched_keys, custom_rules = parse_gitignore_query(query_text, templates)
    for extra in (extra_templates or []):
        if extra in templates and extra not in matched_keys:
            matched_keys.append(extra)

    gitignore_path = folder / ".gitignore"
    existing_text = ""
    if gitignore_path.exists():
        existing_text = gitignore_path.read_text(encoding="utf-8", errors="replace")

    merged_content, _ = merge_gitignore_content(existing_text, matched_keys, custom_rules, templates)
    tracked_warnings, commands = find_tracked_conflicts(folder, merged_content)

    return {
        "ok": True,
        "exists": gitignore_path.exists(),
        "detected": detected,
        "matched_templates": matched_keys,
        "custom_rules": custom_rules,
        "available_templates": [
            {"key": k, "label": v.get("label", k)} for k, v in templates.items()
        ],
        "preview": merged_content,
        "tracked_warnings": tracked_warnings,
        "commands": commands,
    }


def apply_gitignore(folder_str: str, content: str) -> dict:
    """Write the .gitignore file to the target folder."""
    valid, err, folder = validate_folder_path(folder_str)
    if not valid or folder is None:
        return {"ok": False, "error": err}

    if "\x00" in content:
        return {"ok": False, "error": ".gitignore content contains invalid null bytes."}

    gitignore_path = folder / ".gitignore"
    normalized = content.replace("\r\n", "\n")
    if normalized and not normalized.endswith("\n"):
        normalized += "\n"
    gitignore_path.write_text(normalized, encoding="utf-8")

    tracked_warnings, commands = find_tracked_conflicts(folder, normalized)
    return {
        "ok": True,
        "path": str(gitignore_path),
        "tracked_warnings": tracked_warnings,
        "commands": commands,
    }
