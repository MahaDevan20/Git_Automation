"""Git operations: repository inspection, daily work, branches, and cloning."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from core.error_translator import translate_error
from core.gh_ops import check_gh_repo_exists
from core.runner import CommandResult, run_cmd
from core.safety_scanner import scan_folder_for_commit
from core.security import (
    validate_branch_name,
    validate_clone_source,
    validate_folder_path,
    validate_repo_name,
)


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _error(message: str, commands: List[str], fix: str = "", **extra) -> dict:
    """Build a failed response with an optional suggested fix."""
    result = {"ok": False, "error": message, "commands": commands}
    if fix:
        result["fix"] = fix
    result.update(extra)
    return result


def _git_error(res: CommandResult, commands: List[str], **extra) -> dict:
    """Translate a failed Git or gh command into a friendly response."""
    translated = translate_error(res.stderr, res.stdout)
    return _error(translated["message"], commands, translated["fix"], **extra)


def _git(
    folder: Path,
    args: List[str],
    commands: List[str],
    timeout: int = 60,
) -> CommandResult:
    """Run a Git command in folder and append its command text to commands."""
    res = run_cmd(["git", *args], cwd=str(folder), timeout=timeout)
    commands.append(res.command)
    return res


def _require_repo(folder_str: str) -> tuple[Optional[Path], Optional[dict]]:
    """Validate the folder path and check that it is a Git repository.

    Returns (folder, None) on success, or (None, error_result) on failure.
    """
    valid, err, folder = validate_folder_path(folder_str)
    if not valid or folder is None:
        return None, _error(err, [])
    if not (folder / ".git").exists():
        return None, _error(
            "This folder is not a Git repository yet.",
            [],
            "Initialize it in Step 4 (Scan & Create Repo) or select a folder that has a .git directory.",
        )
    return folder, None


def _validate_branch(branch_name: str, label: str = "") -> tuple[Optional[str], Optional[dict]]:
    """Validate a branch name and return it cleaned, or an error result."""
    ok, err = validate_branch_name(branch_name)
    if not ok:
        prefix = f"Invalid {label}: " if label else ""
        return None, _error(f"{prefix}{err}", [])
    return branch_name.strip(), None


def _validate_rel_file(folder: Path, rel_path: str) -> tuple[bool, str]:
    """Ensure rel_path is a safe relative path inside folder (no traversal)."""
    if not isinstance(rel_path, str) or not rel_path.strip() or "\x00" in rel_path:
        return False, "Invalid file path."
    clean = rel_path.strip()
    if clean.startswith("/") or clean.startswith("\\"):
        return False, "File path must be relative to the repository."
    try:
        target = (folder / clean).resolve()
        target.relative_to(folder.resolve())
    except (OSError, ValueError):
        return False, "File path escapes the repository folder."
    return True, ""


def _clean_file_list(
    folder: Path,
    files: Optional[List[str]],
    action: str,
) -> tuple[Optional[List[str]], Optional[dict]]:
    """Validate a list of repository-relative file paths for staging or unstaging."""
    if not files:
        return None, _error(f"No files specified to {action}.", [])
    cleaned: List[str] = []
    for rel in files:
        ok, err = _validate_rel_file(folder, rel)
        if not ok:
            return None, _error(err, [])
        cleaned.append(rel.strip())
    return cleaned, None


# ---------------------------------------------------------------------------
# Repository inspection and creation
# ---------------------------------------------------------------------------

def inspect_folder_repo_state(folder_str: str) -> dict:
    """Inspect whether a folder already has .git, commits, or remotes."""
    valid, err, folder = validate_folder_path(folder_str)
    if not valid or folder is None:
        return _error(err, [])

    has_git = (folder / ".git").exists()
    has_commits = False
    current_branch = ""
    remotes: List[dict] = []
    commands: List[str] = []

    if has_git:
        br_res = _git(folder, ["branch", "--show-current"], commands)
        if br_res.ok:
            current_branch = br_res.stdout.strip()

        rev_res = _git(folder, ["rev-parse", "--verify", "HEAD"], commands)
        has_commits = rev_res.ok

        rem_res = _git(folder, ["remote", "-v"], commands)
        if rem_res.ok and rem_res.stdout:
            seen = set()
            for line in rem_res.stdout.splitlines():
                parts = line.split()
                if len(parts) >= 2 and (parts[0], parts[1]) not in seen:
                    seen.add((parts[0], parts[1]))
                    remotes.append({"name": parts[0], "url": parts[1]})

    return {
        "ok": True,
        "path": str(folder),
        "suggested_repo_name": folder.name,
        "has_git": has_git,
        "has_commits": has_commits,
        "current_branch": current_branch,
        "remotes": remotes,
        "has_remote": bool(remotes),
        "commands": commands,
    }


def create_repository(
    folder_str: str,
    repo_name: str,
    branch_name: str = "main",
    commit_message: str = "Initial commit",
    visibility: str = "private",
    confirm_files: bool = False,
    confirm_warnings: bool = False,
) -> dict:
    """Initialize git (if needed), make a first commit, create a GitHub repo, and push.

    Never overwrites an existing .git remote or an existing GitHub repository.
    """
    commands: List[str] = []

    valid, err, folder = validate_folder_path(folder_str)
    if not valid or folder is None:
        return _error(err, commands)

    ok_repo, err_repo = validate_repo_name(repo_name)
    if not ok_repo:
        return _error(err_repo, commands)

    ok_br, err_br = validate_branch_name(branch_name)
    if not ok_br:
        return _error(err_br, commands)

    clean_msg = (commit_message or "").strip()
    if not clean_msg or "\x00" in clean_msg:
        return _error("Commit message cannot be empty.", commands)

    vis = (visibility or "private").strip().lower()
    if vis not in {"private", "public"}:
        return _error("Visibility must be 'private' or 'public'.", commands)

    # 1. Inspect the folder state (never overwrite .git or remotes).
    state = inspect_folder_repo_state(str(folder))
    commands.extend(state.get("commands", []))
    if not state["ok"]:
        return _error(state["error"], commands)

    if state["has_remote"]:
        return _error(
            "This folder already has a Git remote configured. Git Helper will never overwrite an existing repository or remote.",
            commands,
            "Choose a new project folder, or use Daily Work / Branches to work with the existing remote.",
        )

    if state["has_git"] and state["has_commits"]:
        return _error(
            "This folder already has an initialized Git repository with existing commits.",
            commands,
            "To avoid overwriting or altering existing history, Create Repository only initializes new repositories.",
        )

    # 2. Check that the GitHub repository name is free (never overwrite).
    chk_ok, exists, existing_url, gh_cmds = check_gh_repo_exists(repo_name.strip())
    commands.extend(gh_cmds)
    if not chk_ok:
        return _error(
            existing_url,
            commands,
            "Make sure you are signed in with `gh auth login` and have an internet connection.",
        )
    if exists:
        return _error(
            f"A GitHub repository named '{repo_name.strip()}' already exists ({existing_url}). Git Helper will never overwrite an existing repository.",
            commands,
            "Choose a different repository name and try again.",
        )

    # 3. Scan files for secrets and large files, then ask for confirmation.
    scan = scan_folder_for_commit(str(folder))
    commands.extend(scan.get("commands", []))
    if not scan["ok"]:
        return _error(scan["error"], commands)

    if scan["total_files"] == 0:
        return _error(
            "There are no files to commit in this folder (all files may be ignored by .gitignore).",
            commands,
            "Add at least one file (such as README.md) before creating the repository.",
        )

    if scan["has_blockers"]:
        return _error(
            "One or more files exceed GitHub's 100 MB limit and cannot be pushed.",
            commands,
            "Add the large files to .gitignore or remove them from the folder before continuing.",
            scan=scan,
        )

    if not confirm_files:
        return {
            "ok": False,
            "needs_file_confirmation": True,
            "scan": scan,
            "commands": commands,
        }

    if scan["has_warnings"] and not confirm_warnings:
        return {
            "ok": False,
            "needs_warning_confirmation": True,
            "scan": scan,
            "commands": commands,
        }

    # 4. Initialize git (only when .git does not exist yet).
    clean_branch = branch_name.strip()
    if not state["has_git"]:
        init_res = _git(folder, ["init", "-b", clean_branch], commands)
        if not init_res.ok:
            return _git_error(init_res, commands)
    else:
        # Empty .git without commits: make sure the branch name matches.
        _git(folder, ["branch", "-M", clean_branch], commands)

    # 5. Stage all files and make the first commit.
    add_res = _git(folder, ["add", "--all"], commands)
    if not add_res.ok:
        return _git_error(add_res, commands)

    commit_res = _git(folder, ["commit", "-m", clean_msg], commands)
    if not commit_res.ok:
        return _git_error(commit_res, commands)

    # 6. Create the GitHub repository and push.
    vis_flag = "--private" if vis == "private" else "--public"
    gh_create_res = run_cmd(
        [
            "gh",
            "repo",
            "create",
            repo_name.strip(),
            vis_flag,
            "--source=.",
            "--remote=origin",
            "--push",
        ],
        cwd=str(folder),
        timeout=120,
    )
    commands.append(gh_create_res.command)
    if not gh_create_res.ok:
        return _git_error(gh_create_res, commands, partial_local_commit=True)

    repo_url = next(
        (
            line.strip()
            for line in (gh_create_res.stdout + "\n" + gh_create_res.stderr).splitlines()
            if line.strip().startswith("https://")
        ),
        "",
    )

    return {
        "ok": True,
        "repo_name": repo_name.strip(),
        "branch": clean_branch,
        "visibility": vis,
        "repo_url": repo_url,
        "files_committed": scan["total_files"],
        "commands": commands,
    }


# ---------------------------------------------------------------------------
# Daily work
# ---------------------------------------------------------------------------

def get_repo_status(folder_str: str) -> dict:
    """Return branch, staged, unstaged, and untracked files."""
    folder, err = _require_repo(folder_str)
    if err:
        return err

    commands: List[str] = []
    br_res = _git(folder, ["branch", "--show-current"], commands)
    branch = br_res.stdout.strip() if br_res.ok else ""

    st_res = _git(folder, ["status", "--porcelain=v1", "-uall"], commands)
    if not st_res.ok:
        return _git_error(st_res, commands)

    staged: List[dict] = []
    unstaged: List[dict] = []
    untracked: List[str] = []

    for line in st_res.stdout.splitlines():
        if len(line) < 4:
            continue
        x, y = line[0], line[1]
        filepath = line[3:]
        if " -> " in filepath:
            filepath = filepath.split(" -> ", 1)[1]
        if x == "?" and y == "?":
            untracked.append(filepath)
        else:
            if x not in {" ", "?"}:
                staged.append({"file": filepath, "status": x})
            if y not in {" ", "?"}:
                unstaged.append({"file": filepath, "status": y})

    return {
        "ok": True,
        "branch": branch,
        "staged": staged,
        "unstaged": unstaged,
        "untracked": untracked,
        "commands": commands,
    }


def get_file_diff(folder_str: str, rel_path: str, staged: bool = False) -> dict:
    """Return the unified diff for one file (staged or unstaged)."""
    folder, err = _require_repo(folder_str)
    if err:
        return err

    ok_file, err_file = _validate_rel_file(folder, rel_path)
    if not ok_file:
        return _error(err_file, [])

    args = ["diff"]
    if staged:
        args.append("--cached")
    args.extend(["--", rel_path.strip()])

    commands: List[str] = []
    res = _git(folder, args, commands)
    if not res.ok:
        return _git_error(res, commands)
    return {"ok": True, "diff": res.stdout, "commands": commands}


def stage_files(
    folder_str: str,
    files: Optional[List[str]] = None,
    stage_all: bool = False,
) -> dict:
    """Stage specific files or all changes."""
    folder, err = _require_repo(folder_str)
    if err:
        return err

    if stage_all:
        args = ["add", "--all"]
    else:
        cleaned, file_err = _clean_file_list(folder, files, "stage")
        if file_err:
            return file_err
        args = ["add", "--"] + cleaned

    commands: List[str] = []
    res = _git(folder, args, commands)
    if not res.ok:
        return _git_error(res, commands)
    return {"ok": True, "commands": commands}


def unstage_files(
    folder_str: str,
    files: Optional[List[str]] = None,
    unstage_all: bool = False,
) -> dict:
    """Unstage specific files or all staged changes."""
    folder, err = _require_repo(folder_str)
    if err:
        return err

    if unstage_all:
        args = ["reset", "HEAD"]
    else:
        cleaned, file_err = _clean_file_list(folder, files, "unstage")
        if file_err:
            return file_err
        args = ["reset", "HEAD", "--"] + cleaned

    commands: List[str] = []
    res = _git(folder, args, commands)
    if not res.ok:
        return _git_error(res, commands)
    return {"ok": True, "commands": commands}


def commit_changes(
    folder_str: str,
    message: str,
    confirm_warnings: bool = False,
    amend: bool = False,
    no_verify: bool = False,
) -> dict:
    """Run the safety scanner on the repository and commit staged changes."""
    folder, err = _require_repo(folder_str)
    if err:
        return err

    clean_msg = (message or "").strip()
    if not clean_msg or "\x00" in clean_msg:
        return _error("Commit message cannot be empty.", [])

    commands: List[str] = []

    # Amending can change only the message, so allow it with no staged files.
    st_res = _git(folder, ["diff", "--cached", "--name-only"], commands)
    if not st_res.ok:
        return _git_error(st_res, commands)

    staged_files = [line.strip() for line in st_res.stdout.splitlines() if line.strip()]
    if not staged_files and not amend:
        return _error(
            "There are no staged changes to commit.",
            commands,
            "Stage at least one file before committing.",
        )

    scan = scan_folder_for_commit(str(folder))
    commands.extend(scan.get("commands", []))
    if scan["ok"] and scan["has_blockers"]:
        return _error(
            "One or more files exceed GitHub's 100 MB limit.",
            commands,
            "Unstage and remove or .gitignore the large file before committing.",
            scan=scan,
        )
    if scan["ok"] and scan["has_warnings"] and not confirm_warnings:
        return {
            "ok": False,
            "needs_warning_confirmation": True,
            "scan": scan,
            "commands": commands,
        }

    commit_args = ["commit"]
    if amend:
        commit_args.append("--amend")
    if no_verify:
        commit_args.append("--no-verify")
    commit_args.extend(["-m", clean_msg])

    c_res = _git(folder, commit_args, commands)
    if not c_res.ok:
        return _git_error(c_res, commands)

    return {"ok": True, "stdout": c_res.stdout, "commands": commands}


def push_changes(folder_str: str) -> dict:
    """Push the current branch to origin, setting upstream when needed."""
    folder, err = _require_repo(folder_str)
    if err:
        return err

    commands: List[str] = []
    br_res = _git(folder, ["branch", "--show-current"], commands)
    branch = br_res.stdout.strip() if br_res.ok else ""

    up_res = _git(folder, ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"], commands)
    if up_res.ok:
        push_args = ["push"]
    elif branch:
        push_args = ["push", "-u", "origin", branch]
    else:
        push_args = ["push"]

    p_res = _git(folder, push_args, commands, timeout=120)
    if not p_res.ok:
        return _git_error(p_res, commands)

    return {"ok": True, "stdout": p_res.stdout or p_res.stderr, "commands": commands}


def pull_changes(folder_str: str) -> dict:
    """Pull the latest changes from the remote."""
    folder, err = _require_repo(folder_str)
    if err:
        return err

    commands: List[str] = []
    res = _git(folder, ["pull"], commands, timeout=120)
    if not res.ok:
        return _git_error(res, commands)
    return {"ok": True, "stdout": res.stdout, "commands": commands}


def get_commit_history(folder_str: str, limit: int = 20) -> dict:
    """Return recent commit history."""
    folder, err = _require_repo(folder_str)
    if err:
        return err

    safe_limit = max(1, min(int(limit), 100))
    fmt = "%h%x1f%an%x1f%ar%x1f%s%x1f%D"
    commands: List[str] = []
    res = _git(folder, ["log", f"-n{safe_limit}", f"--pretty=format:{fmt}"], commands)
    if not res.ok:
        if "does not have any commits yet" in res.stderr.lower():
            return {"ok": True, "commits": [], "commands": commands}
        return _git_error(res, commands)

    commits = []
    for line in res.stdout.splitlines():
        parts = line.split("\x1f")
        if len(parts) >= 4:
            commits.append(
                {
                    "hash": parts[0],
                    "author": parts[1],
                    "date": parts[2],
                    "subject": parts[3],
                    "refs": parts[4] if len(parts) > 4 else "",
                }
            )
    return {"ok": True, "commits": commits, "commands": commands}


# ---------------------------------------------------------------------------
# Branches and cloning
# ---------------------------------------------------------------------------

def list_branches(folder_str: str) -> dict:
    """List local and remote branches and report if a merge is in progress."""
    folder, err = _require_repo(folder_str)
    if err:
        return err

    commands: List[str] = []
    cur_res = _git(folder, ["branch", "--show-current"], commands)
    current = cur_res.stdout.strip() if cur_res.ok else ""

    loc_res = _git(folder, ["branch", "--format=%(refname:short)"], commands)
    local_branches = (
        [line.strip() for line in loc_res.stdout.splitlines() if line.strip()]
        if loc_res.ok
        else []
    )

    rem_res = _git(folder, ["branch", "-r", "--format=%(refname:short)"], commands)
    remote_branches = (
        [
            line.strip()
            for line in rem_res.stdout.splitlines()
            if line.strip() and not line.strip().endswith("/HEAD")
        ]
        if rem_res.ok
        else []
    )

    return {
        "ok": True,
        "current": current,
        "local": local_branches,
        "remote": remote_branches,
        "merge_in_progress": (folder / ".git" / "MERGE_HEAD").exists(),
        "commands": commands,
    }


def create_branch(
    folder_str: str,
    branch_name: str,
    switch: bool = True,
    base_ref: str = "",
) -> dict:
    """Create a local branch, optionally from base_ref and optionally switching to it."""
    folder, err = _require_repo(folder_str)
    if err:
        return err

    clean, branch_err = _validate_branch(branch_name)
    if branch_err:
        return branch_err

    clean_base = (base_ref or "").strip()
    if clean_base:
        clean_base, base_err = _validate_branch(clean_base, "base branch")
        if base_err:
            return base_err

    args = ["switch", "-c", clean] if switch else ["branch", clean]
    if clean_base:
        args.append(clean_base)

    commands: List[str] = []
    res = _git(folder, args, commands)
    if not res.ok:
        return _git_error(res, commands)
    return {"ok": True, "branch": clean, "commands": commands}


def switch_branch(folder_str: str, branch_name: str) -> dict:
    """Switch to an existing branch."""
    folder, err = _require_repo(folder_str)
    if err:
        return err

    clean, branch_err = _validate_branch(branch_name)
    if branch_err:
        return branch_err

    commands: List[str] = []
    res = _git(folder, ["switch", clean], commands)
    if not res.ok:
        return _git_error(res, commands)
    return {"ok": True, "branch": clean, "commands": commands}


def merge_branch(folder_str: str, source_branch: str) -> dict:
    """Merge source_branch into the current branch and detect merge conflicts."""
    folder, err = _require_repo(folder_str)
    if err:
        return err

    clean, branch_err = _validate_branch(source_branch)
    if branch_err:
        return branch_err

    commands: List[str] = []
    res = _git(folder, ["merge", clean], commands)
    merge_in_progress = (folder / ".git" / "MERGE_HEAD").exists()

    if not res.ok:
        return _git_error(
            res,
            commands,
            conflict=merge_in_progress,
            merge_in_progress=merge_in_progress,
        )
    return {
        "ok": True,
        "stdout": res.stdout,
        "merge_in_progress": merge_in_progress,
        "commands": commands,
    }


def abort_merge(folder_str: str) -> dict:
    """Abort an in-progress merge conflict."""
    folder, err = _require_repo(folder_str)
    if err:
        return err

    if not (folder / ".git" / "MERGE_HEAD").exists():
        return _error("No merge is currently in progress.", [])

    commands: List[str] = []
    res = _git(folder, ["merge", "--abort"], commands)
    if not res.ok:
        return _git_error(res, commands)
    return {"ok": True, "commands": commands}


def delete_branch(folder_str: str, branch_name: str, force: bool = False) -> dict:
    """Delete a local branch (safe -d by default; -D only when forced)."""
    folder, err = _require_repo(folder_str)
    if err:
        return err

    clean, branch_err = _validate_branch(branch_name)
    if branch_err:
        return branch_err

    flag = "-D" if force else "-d"
    commands: List[str] = []
    res = _git(folder, ["branch", flag, clean], commands)
    if not res.ok:
        unmerged = "not fully merged" in res.stderr.lower()
        result = _git_error(res, commands, unmerged=unmerged)
        if unmerged:
            result["fix"] = (
                "This branch has unmerged commits. Confirm force-delete only if you are sure you want to discard them."
            )
        return result
    return {"ok": True, "branch": clean, "commands": commands}


def clone_repository(source: str, parent_folder_str: str, target_name: str = "") -> dict:
    """Clone a repository URL or GitHub owner/repo slug into parent_folder_str."""
    ok_src, err_src, kind = validate_clone_source(source)
    if not ok_src:
        return _error(err_src, [])

    valid, err, parent_folder = validate_folder_path(parent_folder_str)
    if not valid or parent_folder is None:
        return _error(err, [])

    clean_source = source.strip()
    inferred_name = clean_source.rstrip("/").split("/")[-1]
    if inferred_name.endswith(".git"):
        inferred_name = inferred_name[:-4]

    dest_name = (target_name or "").strip() or inferred_name
    ok_name, err_name = validate_repo_name(dest_name)
    if not ok_name:
        return _error(err_name, [])

    dest_path = parent_folder / dest_name
    if dest_path.exists():
        return _error(
            f"Destination folder already exists: {dest_path}. Git Helper will never overwrite an existing folder.",
            [],
            "Choose a different folder name or parent directory.",
        )

    if kind == "gh_slug":
        args = ["gh", "repo", "clone", clean_source, str(dest_path)]
    else:
        args = ["git", "clone", "--", clean_source, str(dest_path)]

    res = run_cmd(args, cwd=str(parent_folder), timeout=180)
    commands = [res.command]
    if not res.ok:
        return _git_error(res, commands)

    return {"ok": True, "cloned_path": str(dest_path), "commands": commands}


def write_readme_file(folder_str: str, content: str, overwrite: bool = False) -> dict:
    """Create or update README.md in the target folder."""
    valid, err, folder = validate_folder_path(folder_str)
    if not valid or folder is None:
        return {"ok": False, "error": err}

    if not isinstance(content, str) or "\x00" in content:
        return {"ok": False, "error": "Invalid README content."}

    readme_path = folder / "README.md"
    if readme_path.exists() and not overwrite:
        return {"ok": False, "error": "README.md already exists in this folder."}

    normalized = content.replace("\r\n", "\n")
    if normalized and not normalized.endswith("\n"):
        normalized += "\n"
    readme_path.write_text(normalized, encoding="utf-8")
    return {"ok": True, "path": str(readme_path)}
