"""Retrying sender: delivers outbox rows in order with exponential backoff until the backend acknowledges."""
from __future__ import annotations

import logging
import threading
import time

import requests

from smartdump_ai.integrations.backend_client import BackendClient
from smartdump_ai.outbox.store import Outbox

log = logging.getLogger("smartdump.outbox")
# 422 codes that only mean "a prerequisite is not registered YET" - keep retrying instead of discarding the event.
DEPENDENCY_CODES = {"unknown_source", "unknown_model", "unknown_run"}
MAX_BACKOFF = 60.0


def backoff(attempts: int) -> float:
    return min(MAX_BACKOFF, 2.0 ** min(attempts + 1, 10))


class OutboxSender:
    def __init__(self, outbox: Outbox, client: BackendClient, *, clock=time.time, backoff_fn=backoff):
        self.outbox, self.client, self._clock, self._backoff = outbox, client, clock, backoff_fn
        self._stop, self._thread = threading.Event(), None

    def flush_once(self) -> int:
        """Send due rows in order until blocked. Returns the number delivered."""
        delivered = 0
        while True:
            row = self.outbox.head()
            if row is None or row.next_attempt_at > self._clock():
                return delivered
            try:
                reply = self.client.post(row.path, row.body)
            except requests.RequestException as e:                    # backend down / network error
                self.outbox.mark_retry(row.id, f"network: {e.__class__.__name__}", self._backoff(row.attempts))
                log.warning("outbox #%d (%s): backend unreachable, will retry", row.id, row.kind)
                return delivered
            if 200 <= reply.status < 300:
                self.outbox.mark_sent(row.id)
                delivered += 1
                continue
            code = ((reply.body or {}).get("error") or {}).get("code", "")
            retryable = (reply.status in (401, 403, 408, 429) or reply.status >= 500 or code in DEPENDENCY_CODES)
            if retryable:
                self.outbox.mark_retry(row.id, f"http {reply.status} {code}", self._backoff(row.attempts))
                log.warning("outbox #%d (%s): http %s %s, will retry", row.id, row.kind, reply.status, code)
                return delivered
            self.outbox.mark_dead(row.id, f"http {reply.status} {code}: {reply.body}")
            log.error("outbox #%d (%s) permanently rejected: http %s %s", row.id, row.kind, reply.status, code)

    # --- background thread -------------------------------------------------
    def start(self, interval: float = 1.0) -> None:
        def loop():
            while not self._stop.is_set():
                try:
                    self.flush_once()
                except Exception:
                    log.exception("outbox sender error")
                self._stop.wait(interval)
        self._thread = threading.Thread(target=loop, name="outbox-sender", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    def drain(self, timeout: float = 30.0) -> bool:
        """Block until nothing is pending (True) or the timeout passes (False). Messages stay safely queued either way."""
        end = time.time() + timeout
        while time.time() < end:
            if self.outbox.counts()["pending"] == 0:
                return True
            time.sleep(0.2)
        return False
