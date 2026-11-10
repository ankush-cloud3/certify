import os
from datetime import timedelta

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


def _env(key, default=""):
    return os.getenv(key, default)


class Config:
    SECRET_KEY = _env("SECRET_KEY", "dev-only-change-me")
    PUBLIC_URL = _env("PUBLIC_URL", "http://localhost:5000").rstrip("/")

    SITE_NAME = _env("SITE_NAME", "Certify")
    COLLEGE_NAME = _env("COLLEGE_NAME", "B.M.S. College of Engineering")
    COLLEGE_CODE = _env("COLLEGE_CODE", "BMS").upper()

    DB_HOST = _env("DB_HOST", "127.0.0.1")
    DB_PORT = int(_env("DB_PORT", "3306"))
    DB_USER = _env("DB_USER", "certify")
    DB_PASSWORD = _env("DB_PASSWORD", "certify_pass")
    DB_NAME = _env("DB_NAME", "certify")

    UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
    GENERATED_DIR = os.path.join(BASE_DIR, "generated")
    MAX_CONTENT_LENGTH = 25 * 1024 * 1024

    GOOGLE_CLIENT_ID = _env("GOOGLE_CLIENT_ID")
    GOOGLE_CLIENT_SECRET = _env("GOOGLE_CLIENT_SECRET")

    ANTHROPIC_API_KEY = _env("ANTHROPIC_API_KEY")
    ANTHROPIC_MODEL = _env("ANTHROPIC_MODEL", "claude-haiku-5-5")

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = PUBLIC_URL.startswith("https://")
    PERMANENT_SESSION_LIFETIME = timedelta(hours=12)
    TEMPLATES_AUTO_RELOAD = False
