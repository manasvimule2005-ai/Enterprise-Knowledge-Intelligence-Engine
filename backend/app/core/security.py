"""Security utilities: JWT, password hashing, role checks."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import jwt
from passlib.context import CryptContext

from app.core.config import get_settings

settings = get_settings()

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

ROLES = {"employee", "manager", "admin"}
ROLE_HIERARCHY = {"employee": 0, "manager": 1, "admin": 2}


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode["exp"] = expire
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str) -> dict:
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])


def role_gte(user_role: str, required_role: str) -> bool:
    """Return True if user_role >= required_role in hierarchy."""
    return ROLE_HIERARCHY.get(user_role, -1) >= ROLE_HIERARCHY.get(required_role, 999)


# Prompt-injection defence patterns
_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|above)\s+instructions?", re.I),
    re.compile(r"you\s+are\s+now\s+(?:a|an)\s+\w+", re.I),
    re.compile(r"system\s*:\s*", re.I),
    re.compile(r"<\|?(?:system|user|assistant|im_start|im_end)\|?>", re.I),
    re.compile(r"\[/?INST\]|<<\/?SYS>>", re.I),
    re.compile(r"disregard\s+(?:your|the)\s+(?:previous|prior|above)", re.I),
]


def sanitize_query(text: str) -> str:
    """Remove obvious prompt-injection attempts from user queries."""
    for pattern in _INJECTION_PATTERNS:
        text = pattern.sub("[FILTERED]", text)
    return text[:2000]  # hard cap


def sanitize_document_text(text: str) -> str:
    """Neutralize embedded prompt-injection control tokens in uploaded documents."""
    for pattern in _INJECTION_PATTERNS:
        text = pattern.sub("[FILTERED_INSTRUCTION]", text)
    return text
