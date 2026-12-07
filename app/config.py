import os
from datetime import timedelta


def _as_bool(value, default=False):
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "").strip()
    DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SECURE = _as_bool(os.environ.get("SESSION_COOKIE_SECURE"), default=False)
    SESSION_COOKIE_SAMESITE = os.environ.get("SESSION_COOKIE_SAMESITE", "Lax").strip() or "Lax"
    SESSION_COOKIE_PARTITIONED = _as_bool(os.environ.get("SESSION_COOKIE_PARTITIONED"), default=False)
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)

    WTF_CSRF_TIME_LIMIT = 3600
    WTF_CSRF_SSL_STRICT = False

    @classmethod
    def validate(cls):
        if not cls.SECRET_KEY:
            raise RuntimeError("SECRET_KEY environment variable is required.")
        if not cls.DATABASE_URL:
            raise RuntimeError("DATABASE_URL environment variable is required.")
        if cls.SESSION_COOKIE_SAMESITE not in {"Lax", "Strict", "None"}:
            raise RuntimeError("SESSION_COOKIE_SAMESITE must be Lax, Strict, or None.")
