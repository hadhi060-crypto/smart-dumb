"""Turns pipeline activity into outbox messages for the backend: model, run, events, run-finish."""
from __future__ import annotations

import datetime
import uuid

from smartdump_ai.event_intelligence.candidate import EventCandidate
from smartdump_ai.outbox.store import Outbox


def _iso(ts: datetime.datetime | str) -> str:
    return ts if isinstance(ts, str) else ts.astimezone(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def model_id_for(weights_sha256: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"smartdump-model:{weights_sha256}"))


class BackendSink:
    def __init__(self, outbox: Outbox):
        self.outbox = outbox
        self.run_id = self.source_id = self.source_type = self.model_id = None

    def run_started(self, record, detector) -> None:
        self.run_id, self.source_id, self.source_type = record.run_id, record.source_id, record.source_type
        self.model_id = model_id_for(detector.weights_sha256)
        self.outbox.enqueue("model", "/ai/models", {
            "id": self.model_id, "name": detector.weights.stem, "version": "ultralytics",
            "weights_sha256": detector.weights_sha256, "task": "detection"})
        self.outbox.enqueue("run", "/ai/runs", {
            "id": record.run_id, "source_id": record.source_id, "model_id": self.model_id,
            "source_type": record.source_type, "started_at": _iso(record.started_at),
            "config": {"device": record.device}}, dedupe_key=f"run:{record.run_id}")

    def event(self, c: EventCandidate, evidence: list[dict] | None = None, evidence_complete: bool = False) -> None:
        self.outbox.enqueue("event", "/ai/events", {
            "schema_version": "1.0", "idempotency_key": c.idempotency_key, "source_id": self.source_id,
            "source_type": self.source_type, "processing_run_id": self.run_id, "model_id": self.model_id,
            "event_type": c.event_type, "started_at": _iso(c.started_at),
            "ended_at": _iso(c.ended_at) if c.ended_at else None, "zone_id": c.zone_id, "score": c.score,
            "reasoning": c.reasoning, "track_refs": c.track_refs, "evidence": evidence or [],
            "evidence_complete": evidence_complete}, dedupe_key=c.idempotency_key)

    def run_finished(self, record) -> None:
        self.outbox.enqueue("run_finish", f"/ai/runs/{record.run_id}/finish", {
            "status": record.status if record.status != "running" else "completed",
            "ended_at": _iso(record.ended_at), "avg_fps": record.pipeline_fps}, dedupe_key=f"runfin:{record.run_id}")
