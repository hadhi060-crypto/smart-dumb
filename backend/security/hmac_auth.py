"""HMAC request signing for the AI engine (INV-07: this identity can only reach ingestion + health endpoints).

Signature = hex(HMAC-SHA256(secret, METHOD + "\n" + PATH + "\n" + TIMESTAMP + "\n" + BODY))
Headers: X-Client-Id, X-Timestamp (unix seconds), X-Signature.  Requests more than HMAC_WINDOW_SECONDS
(default 300) away from server time are rejected - this limits replay of captured requests. [PROPOSED] ADR-192.
"""
import functools
import hashlib
import hmac
import time

from flask import current_app, g, request

from middleware.errors import ApiError


def expected_signature(secret: str, method: str, path: str, timestamp: str, body: bytes) -> str:
    msg = f"{method.upper()}\n{path}\n{timestamp}\n".encode() + body
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


def require_ai_signature(permission: str):
    """Authenticate as the AI client. `permission` documents the RBAC permission this endpoint needs
    (ai.ingest / ai.health); the machine identity holds exactly those two and nothing else."""
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            cfg = current_app.config
            client_id = request.headers.get("X-Client-Id", "")
            ts = request.headers.get("X-Timestamp", "")
            sig = request.headers.get("X-Signature", "")
            if not (client_id and ts and sig):
                raise ApiError(401, "missing_signature_headers", "X-Client-Id, X-Timestamp and X-Signature are required")
            if not (cfg["AI_CLIENT_ID"] and cfg["AI_CLIENT_SECRET"]) or \
                    not hmac.compare_digest(client_id, cfg["AI_CLIENT_ID"]):
                raise ApiError(401, "unknown_client", "Unknown client")
            try:
                skew = abs(time.time() - int(ts))
            except ValueError:
                raise ApiError(401, "invalid_timestamp", "X-Timestamp must be unix seconds")
            if skew > cfg["HMAC_WINDOW_SECONDS"]:
                raise ApiError(401, "stale_timestamp", "Timestamp outside the allowed window")
            want = expected_signature(cfg["AI_CLIENT_SECRET"], request.method, request.path, ts, request.get_data())
            if not hmac.compare_digest(want, sig):
                raise ApiError(401, "invalid_signature", "Signature does not match")
            g.ai_client_id = client_id
            g.ai_permission = permission
            return fn(*args, **kwargs)
        return wrapper
    return deco
