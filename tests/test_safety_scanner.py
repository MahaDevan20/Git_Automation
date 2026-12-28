"""Tests for pre-commit safety scanner (secrets and large files)."""

import config
from core.safety_scanner import scan_folder_for_commit


def test_scanner_detects_secrets_and_respects_gitignore(tmp_path):
    (tmp_path / "app.py").write_text("print('hello')\n", encoding="utf-8")
    (tmp_path / ".env").write_text("SECRET=abc\n", encoding="utf-8")
    (tmp_path / "keys.txt").write_text("token = 'ghp_123456789012345678901234567890'\n", encoding="utf-8")

    scan = scan_folder_for_commit(str(tmp_path))
    assert scan["ok"] is True
    assert scan["has_warnings"] is True
    flagged = {s["file"] for s in scan["secrets_found"]}
    assert ".env" in flagged
    assert "keys.txt" in flagged

    # Now ignore .env and keys.txt via .gitignore
    (tmp_path / ".gitignore").write_text(".env\nkeys.txt\n", encoding="utf-8")
    scan2 = scan_folder_for_commit(str(tmp_path))
    assert scan2["has_warnings"] is False
    assert "app.py" in scan2["files"]
    assert ".env" not in scan2["files"]


def test_scanner_detects_large_files(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LARGE_FILE_WARN_BYTES", 100)
    monkeypatch.setattr(config, "LARGE_FILE_BLOCK_BYTES", 200)

    (tmp_path / "medium.bin").write_bytes(b"x" * 150)
    scan_warn = scan_folder_for_commit(str(tmp_path))
    assert scan_warn["has_warnings"] is True
    assert scan_warn["has_blockers"] is False

    (tmp_path / "huge.bin").write_bytes(b"x" * 250)
    scan_block = scan_folder_for_commit(str(tmp_path))
    assert scan_block["has_blockers"] is True
