import datetime
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import (AiEvent, AiModel, EventEvidence, EvidenceAsset, ProcessingRun, SystemHealth, VideoSource)


def get_model(s: Session, model_id) -> AiModel | None:
    return s.get(AiModel, model_id)


def get_model_by_identity(s: Session, name: str, version: str, sha: str) -> AiModel | None:
    return s.scalar(select(AiModel).where(AiModel.name == name, AiModel.version == version, AiModel.weights_sha256 == sha))


def get_run(s: Session, run_id) -> ProcessingRun | None:
    return s.get(ProcessingRun, run_id)


def get_source(s: Session, source_id) -> VideoSource | None:
    return s.get(VideoSource, source_id)


def get_event_by_key(s: Session, key) -> AiEvent | None:
    return s.scalar(select(AiEvent).where(AiEvent.idempotency_key == key))


def get_event(s: Session, event_id) -> AiEvent | None:
    return s.get(AiEvent, event_id)


def get_asset_by_path(s: Session, rel_path: str) -> EvidenceAsset | None:
    return s.scalar(select(EvidenceAsset).where(EvidenceAsset.relative_path == rel_path))


def evidence_for_event(s: Session, event_id) -> list[EvidenceAsset]:
    q = (select(EvidenceAsset).join(EventEvidence, EventEvidence.asset_id == EvidenceAsset.id)
         .where(EventEvidence.event_id == event_id).order_by(EvidenceAsset.captured_at))
    return list(s.scalars(q))


def list_events(s: Session, *, status: str | None, source_type: str | None, limit: int, offset: int):
    q = select(AiEvent)
    cq = select(func.count()).select_from(AiEvent)
    for col, val in ((AiEvent.status, status), (AiEvent.source_type, source_type)):
        if val:
            q, cq = q.where(col == val), cq.where(col == val)
    q = q.order_by(AiEvent.started_at.desc()).limit(limit).offset(offset)
    return list(s.scalars(q)), s.scalar(cq)


def add_health(s: Session, **kw) -> SystemHealth:
    row = SystemHealth(**kw)
    s.add(row)
    return row
