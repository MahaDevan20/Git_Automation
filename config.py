"""Application configuration and constants for Git Helper."""

import os
import secrets

HOST = "127.0.0.1"
DEFAULT_PORT = int(os.environ.get("GIT_HELPER_PORT", "5050"))

# Secret key for Flask session / CSRF (ephemeral per run if not provided)
SECRET_KEY = os.environ.get("GIT_HELPER_SECRET_KEY") or secrets.token_hex(32)

# Safety scanner thresholds
LARGE_FILE_WARN_BYTES = 50 * 1024 * 1024   # 50 MB
LARGE_FILE_BLOCK_BYTES = 100 * 1024 * 1024  # 100 MB (GitHub hard limit)
MAX_TEXT_SCAN_BYTES = 2 * 1024 * 1024       # Skip regex content scan on files > 2 MB

# Secret file name patterns (case-insensitive)
SECRET_FILENAMES = {
    ".env",
    ".env.local",
    ".env.development",
    ".env.production",
    ".env.test",
    "id_rsa",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    "credentials.json",
    "service-account.json",
    ".npmrc",
    ".pypirc",
    "secrets.yml",
    "secrets.yaml",
}

SECRET_EXTENSIONS = {".pem", ".key", ".p12", ".pfx", ".jks", ".keystore"}

# Regexes for secret content scanning: (label, pattern)
SECRET_CONTENT_PATTERNS = [
    ("Private Key Header", r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----"),
    ("GitHub Token", r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
    ("GitHub Fine-Grained Token", r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    ("AWS Access Key ID", r"\bAKIA[0-9A-Z]{16}\b"),
    ("Slack Token", r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b"),
    ("Stripe Secret Key", r"\b(?:sk|rk)_live_[0-9A-Za-z]{16,}\b"),
    ("Generic API Key/Secret Assignment", r"(?i)\b(?:api_key|apikey|secret_key|access_token|private_key|auth_token)\s*[:=]\s*['\"][A-Za-z0-9_\-/.+]{12,}['\"]"),
]
