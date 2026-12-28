"""Safe subprocess runner for Git and GitHub CLI commands.

All external commands are executed with argument lists and shell=False.
"""

from __future__ import annotations

import os
import shlex
import subprocess
from dataclasses import dataclass
from typing import List, Optional


def format_command(args: List[str]) -> str:
    """Return a human-readable command string for display."""
    if os.name == "nt":
        return subprocess.list2cmdline(args)
    return shlex.join(args)


@dataclass
class CommandResult:
    ok: bool
    returncode: int
    stdout: str
    stderr: str
    command: str
    cwd: Optional[str] = None
    timed_out: bool = False
    not_found: bool = False

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "returncode": self.returncode,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "command": self.command,
            "cwd": self.cwd,
            "timed_out": self.timed_out,
            "not_found": self.not_found,
        }


def run_cmd(
    args: List[str],
    cwd: Optional[str] = None,
    timeout: int = 60,
    env_overrides: Optional[dict] = None,
) -> CommandResult:
    """Execute a command safely without shell=True."""
    if not isinstance(args, list) or not args or not all(isinstance(a, str) for a in args):
        raise ValueError("Command arguments must be a non-empty list of strings.")

    cmd_str = format_command(args)
    env = os.environ.copy()
    # Prevent git from hanging on interactive credential/editor prompts
    env.setdefault("GIT_TERMINAL_PROMPT", "0")
    if env_overrides:
        env.update(env_overrides)

    try:
        proc = subprocess.run(
            args,
            cwd=cwd,
            capture_output=True,
            text=True,
            shell=False,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        return CommandResult(
            ok=(proc.returncode == 0),
            returncode=proc.returncode,
            stdout=proc.stdout.strip(),
            stderr=proc.stderr.strip(),
            command=cmd_str,
            cwd=cwd,
        )
    except FileNotFoundError:
        return CommandResult(
            ok=False,
            returncode=127,
            stdout="",
            stderr=f"Executable not found: {args[0]}",
            command=cmd_str,
            cwd=cwd,
            not_found=True,
        )
    except subprocess.TimeoutExpired:
        return CommandResult(
            ok=False,
            returncode=124,
            stdout="",
            stderr=f"Command timed out after {timeout} seconds.",
            command=cmd_str,
            cwd=cwd,
            timed_out=True,
        )
