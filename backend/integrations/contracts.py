"""Loads JSON Schemas from /contracts (the single source of truth) and validates payloads against them."""
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

CONTRACTS_DIR = Path(__file__).resolve().parents[2] / "contracts"
_FILES = {"ai_event": "ai-events/ai_event.v1.schema.json",
          "evidence_metadata": "evidence/evidence_metadata.v1.schema.json"}


def _load(name: str) -> dict:
    return json.loads((CONTRACTS_DIR / _FILES[name]).read_text(encoding="utf-8"))


def _registry() -> Registry:
    reg = Registry()
    for n in _FILES:
        doc = _load(n)
        reg = reg.with_resource(doc["$id"], Resource.from_contents(doc))
    return reg


_REGISTRY = _registry()


def validator(name: str) -> Draft202012Validator:
    return Draft202012Validator(_load(name), registry=_REGISTRY, format_checker=FormatChecker())


def errors(name: str, payload) -> list[dict]:
    """Return a list of {path, message}; empty list means the payload is valid."""
    return [{"path": "/".join(str(p) for p in e.absolute_path) or "(root)", "message": e.message}
            for e in sorted(validator(name).iter_errors(payload), key=lambda e: list(e.absolute_path))]
