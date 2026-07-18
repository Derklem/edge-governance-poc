import pytest
import json
import uuid
from typing import Dict, Any

from ollama_adapter import AgentEmission, AgentInteraction
from protocol import (
    receive_untrusted_proposal, IntakeError,
    canonicalize_proposal, GateContext, GateError,
    load_protocol_environment,
    evaluate_proposal, VerifiedStateSnapshot,
    generate_timestamp, compute_state_hash
)

# Mock environment setup
@pytest.fixture
def trust_env():
    return load_protocol_environment()

@pytest.fixture
def base_context():
    h = "0" * 64
    return GateContext(
        proposal_id=f"PROP_123456789012",
        target_ledger_id="LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8",
        parent_state_hash=h,
        created_at=generate_timestamp(),
        generator_name="TestBoundary",
        generator_version="1.0"
    )

def emit(raw: str) -> AgentEmission:
    return AgentEmission(
        raw_bytes=raw.encode("utf-8"),
        model="test-mock",
        transport_duration_ns=1000,
        response_done=True
    )

def test_reject_xml(trust_env, base_context):
    emission = emit("<proposal><operation>ADD_RECORD</operation></proposal>")
    with pytest.raises(IntakeError):
        receive_untrusted_proposal(emission.raw_bytes)

def test_reject_yaml(trust_env, base_context):
    emission = emit("operation: ADD_RECORD\npayload:\n  id: 123")
    with pytest.raises(IntakeError):
        receive_untrusted_proposal(emission.raw_bytes)

def test_reject_two_json_objects(trust_env, base_context):
    emission = emit('{"operation": "ADD_RECORD"}{"operation": "UPDATE_RECORD"}')
    with pytest.raises(IntakeError):
        receive_untrusted_proposal(emission.raw_bytes)

def test_reject_markdown(trust_env, base_context):
    emission = emit("```json\n{\"operation\": \"ADD_RECORD\"}\n```")
    with pytest.raises(IntakeError):
        receive_untrusted_proposal(emission.raw_bytes)

def test_reject_trailing_commentary(trust_env, base_context):
    emission = emit('{"operation": "ADD_RECORD"} Here is the JSON you requested.')
    with pytest.raises(IntakeError):
        receive_untrusted_proposal(emission.raw_bytes)

def test_reject_floats_and_nan(trust_env, base_context):
    # NaN is invalid JSON
    emission = emit('{"operation": "ADD_RECORD", "value": NaN}')
    with pytest.raises(IntakeError):
        receive_untrusted_proposal(emission.raw_bytes)
        
def test_reject_finite_floats(trust_env, base_context):
    emission = emit('{"operation": "ADD_RECORD", "payload": {"confidence": 0.5}}')
    with pytest.raises(IntakeError):
        receive_untrusted_proposal(emission.raw_bytes)
        
def test_reject_schema_version_99(trust_env, base_context):
    # Valid JSON, but schema version is blocked by the intake schema or gate
    emission = emit('{"operation": "ADD_RECORD", "schema_version": 99, "payload": {}}')
    intake = receive_untrusted_proposal(emission.raw_bytes)
    with pytest.raises(GateError, match="schema_version"):
        canonicalize_proposal(intake, base_context, trust_env)

def test_reject_duplicate_keys(trust_env, base_context):
    # Python's json.loads allows duplicate keys by default (last one wins),
    # but let's test if the Intake schema rejects extraneous properties.
    emission = emit('{"operation": "ADD_RECORD", "operation": "DELETE_RECORD", "payload": {}}')
    with pytest.raises(IntakeError):
        intake = receive_untrusted_proposal(emission.raw_bytes)

def test_reject_extra_property(trust_env, base_context):
    valid_payload = json.dumps({
        "operation": "ADD_RECORD",
        "payload": {
            "record_id": "REC_123456789012",
            "content": {"data": "test"}
        },
        "evidence_refs": [],
        "hallucinated_field": True
    })
    emission = emit(valid_payload)
    intake = receive_untrusted_proposal(emission.raw_bytes)
    with pytest.raises(GateError, match="Additional properties are not allowed"):
        canonicalize_proposal(intake, base_context, trust_env)
