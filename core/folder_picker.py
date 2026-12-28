"""Native OS folder picker dialog with cross-platform fallbacks."""

from __future__ import annotations

import platform
import shutil
import sys
from core.runner import run_cmd
from core.security import validate_folder_path


_TK_SCRIPT = (
    "import tkinter as tk\n"
    "from tkinter import filedialog\n"
    "root = tk.Tk()\n"
    "root.withdraw()\n"
    "try:\n"
    "    root.attributes('-topmost', True)\n"
    "except Exception:\n"
    "    pass\n"
    "path = filedialog.askdirectory(title='Select Project Folder')\n"
    "root.destroy()\n"
    "print(path or '')\n"
)


def _try_native_command() -> tuple[bool, bool, str, str]:
    """Try tkinter first, then OS-native folder dialogs.

    Returns (ran_ok, cancelled, chosen_path, last_error).
    """
    # 1. Try tkinter
    res = run_cmd([sys.executable, "-c", _TK_SCRIPT], timeout=120)
    if res.ok:
        chosen = res.stdout.strip()
        return True, (not chosen), chosen, ""

    sys_name = platform.system().lower()

    # 2. Linux fallbacks: zenity, kdialog, yad
    if sys_name == "linux":
        if shutil.which("zenity"):
            z = run_cmd(["zenity", "--file-selection", "--directory", "--title=Select Project Folder"], timeout=120)
            if z.ok:
                return True, False, z.stdout.strip(), ""
            if z.returncode == 1:
                return True, True, "", ""
        if shutil.which("kdialog"):
            k = run_cmd(["kdialog", "--getexistingdirectory", ".", "--title", "Select Project Folder"], timeout=120)
            if k.ok:
                return True, False, k.stdout.strip(), ""
            if k.returncode == 1:
                return True, True, "", ""
        if shutil.which("yad"):
            y = run_cmd(["yad", "--file", "--directory", "--title=Select Project Folder"], timeout=120)
            if y.ok:
                return True, False, y.stdout.strip(), ""
            if y.returncode == 1:
                return True, True, "", ""

    # 3. macOS fallback: osascript
    if sys_name == "darwin" and shutil.which("osascript"):
        m = run_cmd(["osascript", "-e", 'POSIX path of (choose folder with prompt "Select Project Folder")'], timeout=120)
        if m.ok:
            return True, False, m.stdout.strip(), ""
        if "User canceled" in m.stderr or m.returncode == 1:
            return True, True, "", ""

    # 4. Windows fallback: PowerShell FolderBrowserDialog
    if sys_name == "windows" and shutil.which("powershell"):
        ps_script = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            "$d = New-Object System.Windows.Forms.FolderBrowserDialog; "
            "$d.Description = 'Select Project Folder'; "
            "if ($d.ShowDialog() -eq 'OK') { Write-Output $d.SelectedPath }"
        )
        w = run_cmd(["powershell", "-NoProfile", "-Command", ps_script], timeout=120)
        if w.ok:
            chosen = w.stdout.strip()
            return True, (not chosen), chosen, ""

    return False, False, "", res.stderr


def pick_folder_native() -> dict:
    """Open a native folder dialog and return the chosen directory."""
    ran_ok, cancelled, chosen, detail = _try_native_command()
    if not ran_ok:
        return {
            "ok": False,
            "cancelled": False,
            "path": "",
            "error": "Native folder dialog is unavailable in this environment. Please paste the folder path instead.",
            "detail": detail,
        }
    if cancelled or not chosen:
        return {"ok": True, "cancelled": True, "path": ""}

    valid, err, resolved = validate_folder_path(chosen)
    if not valid or resolved is None:
        return {"ok": False, "cancelled": False, "path": "", "error": err}

    return {"ok": True, "cancelled": False, "path": str(resolved)}
