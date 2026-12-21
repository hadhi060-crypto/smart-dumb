"""Configuration, read from environment / .env (git-ignored). Never hard-code secrets."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def default_config() -> dict:
    return {
        "DATABASE_URL": os.environ.get("DATABASE_URL", ""),
        "SECRET_KEY": os.environ.get("SECRET_KEY", ""),
        # Session lifetime: default 8 hours [PROPOSED default, user to confirm]
        "SESSION_LIFETIME_MINUTES": int(os.environ.get("SESSION_LIFETIME_MINUTES", "480")),
        "SESSION_COOKIE_NAME": "sd_session",
        "SESSION_COOKIE_SECURE": os.environ.get("SESSION_COOKIE_SECURE", "0") == "1",  # set 1 behind HTTPS
        "LOGIN_RATE_LIMIT": os.environ.get("LOGIN_RATE_LIMIT", "10 per minute"),
        "RATELIMIT_ENABLED": True,
        "RATELIMIT_STORAGE_URI": "memory://",
        "MIN_PASSWORD_LENGTH": 10,
        "REPORT_RATE_LIMIT": "10 per hour",      # [PROPOSED] ADR-192, per IP
        "TRACKING_RATE_LIMIT": "30 per minute",  # per IP
        "EVIDENCE_DIR": os.environ.get("EVIDENCE_DIR", "./evidence-store"),
        "MAX_CONTENT_LENGTH": 60 * 1024 * 1024,  # hard cap on any request body (uploads: 10 MB/image checked separately)
        "AI_CLIENT_ID": os.environ.get("AI_CLIENT_ID", ""),
        "AI_CLIENT_SECRET": os.environ.get("AI_CLIENT_SECRET", ""),
        "HMAC_WINDOW_SECONDS": 300,  # [PROPOSED] 5 minutes
        # flask-smorest / OpenAPI
        "API_TITLE": "SmartDump AI API",
        "API_VERSION": "v1",
        "OPENAPI_VERSION": "3.0.3",
        "OPENAPI_URL_PREFIX": "/api/v1",
        "OPENAPI_JSON_PATH": "openapi.json",
        "OPENAPI_SWAGGER_UI_PATH": "/docs",
        "OPENAPI_SWAGGER_UI_URL": "https://cdn.jsdelivr.net/npm/swagger-ui-dist/",
        "PROPAGATE_EXCEPTIONS": False,
    }
