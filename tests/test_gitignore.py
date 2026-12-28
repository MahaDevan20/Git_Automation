"""Tests for offline .gitignore builder."""

import subprocess
from core.gitignore_builder import apply_gitignore, preview_gitignore


def test_detect_and_merge_without_duplicates(tmp_path):
    (tmp_path / "requirements.txt").write_text("flask\n", encoding="utf-8")
    (tmp_path / ".gitignore").write_text("# existing\n__pycache__/\n*.log\n", encoding="utf-8")

    res = preview_gitignore(str(tmp_path), query_text="python, logs, custom_dir/")
    assert res["ok"] is True
    assert any(d["template"] == "python" for d in res["detected"])
    preview = res["preview"]

    # __pycache__/ and *.log must appear only once (no duplicates)
    lines = [ln.strip() for ln in preview.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    assert lines.count("__pycache__/") == 1
    assert lines.count("*.log") == 1
    assert "custom_dir/" in lines


def test_tracked_file_warning(tmp_path):
    subprocess.run(["git", "init", "-b", "main"], cwd=tmp_path, check=True, capture_output=True)
    secret_env = tmp_path / ".env"
    secret_env.write_text("API_KEY=123\n", encoding="utf-8")
    subprocess.run(["git", "add", ".env"], cwd=tmp_path, check=True, capture_output=True)

    res = preview_gitignore(str(tmp_path), query_text="env")
    assert res["ok"] is True
    assert ".env" in res["tracked_warnings"]

    saved = apply_gitignore(str(tmp_path), res["preview"])
    assert saved["ok"] is True
    assert (tmp_path / ".gitignore").exists()
