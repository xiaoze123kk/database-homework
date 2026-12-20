"""密码哈希、访问令牌与签到码。"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import string

PBKDF2_ITERATIONS = 260_000
HASH_SCHEME = "pbkdf2_sha256"

_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # 去掉 I/O/0/1，便于人工输入


def hash_password(password: str, *, iterations: int = PBKDF2_ITERATIONS) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"{HASH_SCHEME}${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations_raw, salt_hex, digest_hex = stored.split("$", 3)
        if scheme != HASH_SCHEME:
            return False
        iterations = int(iterations_raw)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (ValueError, TypeError):
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(actual, expected)


def password_problem(password: object) -> str | None:
    """返回密码规则问题描述；满足规则时返回 None。"""
    if not isinstance(password, str) or not password:
        return "密码不能为空"
    if len(password) < 8 or len(password) > 64:
        return "密码长度需为 8–64 位"
    if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
        return "密码必须同时包含字母和数字"
    return None


def generate_session_token() -> str:
    return secrets.token_urlsafe(36)


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_check_in_code(length: int = 8) -> str:
    return "".join(secrets.choice(_CODE_ALPHABET) for _ in range(length))


def normalize_check_in_code(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return "".join(ch for ch in value.upper() if ch in string.ascii_uppercase + string.digits)
