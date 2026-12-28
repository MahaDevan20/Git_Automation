"""Translate raw Git and GitHub CLI errors into clear messages with suggested fixes."""

from __future__ import annotations

from typing import Dict


_ERROR_RULES = [
    (
        "not a git repository",
        "This folder is not a Git repository yet.",
        "Initialize Git in this folder first (or choose a folder that has a .git directory).",
    ),
    (
        "unknown option `cached'",
        "This folder is not a Git repository yet.",
        "Initialize Git in Step 4 (Scan & Create Repo) or choose a folder that already has a .git directory.",
    ),
    (
        "nothing to commit",
        "There are no file changes to commit.",
        "Add or modify files in the folder, or check your .gitignore if expected files are being ignored.",
    ),
    (
        "author identity unknown",
        "Git does not know your name or email yet.",
        "Go to Setup Check and save your Git user name and email.",
    ),
    (
        "already exists",
        "A repository or resource with this name already exists.",
        "Choose a different repository name so nothing is overwritten.",
    ),
    (
        "remote origin already exists",
        "This repository already has a remote named 'origin'.",
        "We never overwrite existing remotes. Use a fresh folder or manage the existing remote directly.",
    ),
    (
        "authentication failed",
        "GitHub authentication failed.",
        "Run `gh auth login` in your terminal to refresh your GitHub sign-in.",
    ),
    (
        "not logged into any github hosts",
        "You are not signed in to GitHub CLI (gh).",
        "Run `gh auth login` in your terminal and complete the browser sign-in.",
    ),
    (
        "could not resolve host",
        "Network error: could not reach GitHub.",
        "Check your internet connection and try again.",
    ),
    (
        "repository not found",
        "The remote GitHub repository was not found (it may have been deleted or renamed).",
        "Check the repository on GitHub, or create a new repository first.",
    ),
    (
        "src refspec",
        "The branch has no commits yet, so it cannot be pushed.",
        "Create an initial commit first before pushing to GitHub.",
    ),
    (
        "large files",
        "Push rejected because a file exceeds GitHub's 100 MB limit.",
        "Remove the large file or add it to .gitignore before committing.",
    ),
    (
        "non-fast-forward",
        "Your local branch is behind the remote branch on GitHub.",
        "Pull the latest changes first (`git pull`), then push again.",
    ),
    (
        "no tracking information",
        "This local branch is not linked to a remote branch yet.",
        "Push with upstream tracking (`git push -u origin <branch>`) or specify the remote branch.",
    ),
    (
        "your local changes to the following files would be overwritten",
        "Pulling would overwrite your uncommitted local changes.",
        "Commit or stash your changes first, then pull again.",
    ),
    (
        "automatic merge failed",
        "Git encountered a merge conflict while pulling.",
        "Resolve the conflicted files in your editor, stage them, and commit (or abort the merge).",
    ),
]


def translate_error(raw_stderr: str, raw_stdout: str = "") -> Dict[str, str]:
    """Return a user-friendly title/message and suggested fix for a Git/gh error."""
    combined = "\n".join(p for p in (raw_stderr, raw_stdout) if p).strip()
    low = combined.lower()

    for needle, friendly, fix in _ERROR_RULES:
        if needle in low:
            return {
                "message": friendly,
                "fix": fix,
                "raw": combined,
            }

    return {
        "message": combined or "An unexpected Git or GitHub CLI error occurred.",
        "fix": "Review the command output below and check your repository and GitHub CLI status.",
        "raw": combined,
    }
