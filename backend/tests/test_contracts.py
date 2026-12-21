import json
from pathlib import Path

import pytest

from integrations import contracts

EX = contracts.CONTRACTS_DIR / "examples"
VALID = sorted((EX / "valid").glob("*.json"))
INVALID = sorted((EX / "invalid").glob("*.json"))


def kind(p: Path) -> str:
    return "evidence_metadata" if p.name.startswith("evidence_metadata") else "ai_event"


def test_examples_exist():
    assert len(VALID) >= 3 and len(INVALID) >= 8


@pytest.mark.parametrize("path", VALID, ids=lambda p: p.name)
def test_valid_examples_validate(path):
    assert contracts.errors(kind(path), json.loads(path.read_text())) == []


@pytest.mark.parametrize("path", INVALID, ids=lambda p: p.name)
def test_invalid_examples_are_rejected_with_a_clear_error(path):
    errs = contracts.errors(kind(path), json.loads(path.read_text()))
    assert errs, f"{path.name} should be rejected"
    assert all(e["path"] and e["message"] for e in errs)


def test_schema_files_are_valid_json_schemas():
    from jsonschema import Draft202012Validator
    for n in ("ai_event", "evidence_metadata"):
        Draft202012Validator.check_schema(contracts._load(n))


def test_contract_uses_score_never_probability():
    props = contracts._load("ai_event")["properties"]
    assert "score" in props and "probability" not in props


def test_required_fields_never_silently_removed():
    """Guard for the 'no silent removal' rule: v1 required fields are frozen."""
    frozen = {"schema_version", "idempotency_key", "source_id", "source_type", "processing_run_id", "model_id",
              "event_type", "started_at", "score", "reasoning", "evidence", "evidence_complete"}
    assert frozen <= set(contracts._load("ai_event")["required"])


def test_generated_frontend_types_match_contracts():
    """Frontend Zod/TS types must be regenerated whenever a contract changes."""
    import subprocess
    import sys
    script = contracts.CONTRACTS_DIR.parent / "infrastructure" / "scripts" / "gen_ts_types.py"
    r = subprocess.run([sys.executable, str(script), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
