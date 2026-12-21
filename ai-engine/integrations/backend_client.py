"""Signs and sends requests to the backend. Signature scheme (must match backend/security/hmac_auth.py):

    HMAC-SHA256(secret, METHOD + "\\n" + PATH + "\\n" + TIMESTAMP + "\\n" + BODY)  -> hex
    headers: X-Client-Id, X-Timestamp (unix seconds), X-Signature
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass

import requests

API_PREFIX = "/api/v1"


def sign(secret: str, method: str, path: str, timestamp: str, body: bytes) -> str:
    msg = f"{method.upper()}\n{path}\n{timestamp}\n".encode() + body
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


@dataclass
class Reply:
    status: int
    body: dict | None


class BackendClient:
    def __init__(self, base_url: str, client_id: str, secret: str, timeout: float = 5.0):
        self.base_url, self.client_id, self.secret, self.timeout = base_url.rstrip("/"), client_id, secret, timeout

    def post(self, path: str, payload: dict) -> Reply:
        """`path` is relative to /api/v1, e.g. '/ai/events'. Raises requests.RequestException on network failure."""
        full_path = API_PREFIX + path
        body = json.dumps(payload, separators=(",", ":")).encode()
        ts = str(int(time.time()))
        headers = {"Content-Type": "application/json", "X-Client-Id": self.client_id, "X-Timestamp": ts,
                   "X-Signature": sign(self.secret, "POST", full_path, ts, body)}
        r = requests.post(self.base_url + full_path, data=body, headers=headers, timeout=self.timeout)
        try:
            data = r.json() if r.content else None
        except ValueError:
            data = None
        return Reply(r.status_code, data)
