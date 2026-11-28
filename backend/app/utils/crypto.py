import base64
import hashlib
import os
from cryptography.fernet import Fernet, InvalidToken


def _get_fernet() -> Fernet:
    """Return a Fernet instance using ENCRYPTION_KEY or a deterministic fallback from SECRET_KEY."""
    key = os.getenv("ENCRYPTION_KEY", "").strip()
    if key:
        return Fernet(key.encode("utf-8"))
    secret = os.getenv("SECRET_KEY", "dev-secret-key-change-in-production").encode("utf-8")
    derived = base64.urlsafe_b64encode(hashlib.sha256(secret).digest())
    return Fernet(derived)


def encrypt_secret(plaintext: str) -> str:
    """Encrypt a sensitive string (e.g., OAuth refresh token) for at-rest storage."""
    if not plaintext:
        return ""
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt a stored secret; returns empty string if invalid or empty."""
    if not ciphertext:
        return ""
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return ""
