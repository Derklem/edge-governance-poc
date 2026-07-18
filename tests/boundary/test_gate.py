import pytest

from protocol.gate import canonicalize_proposal, GateContext, GateError

@pytest.fixture
def valid_context():
    return GateContext(
        proposal_id="PROP_000000000001",
        target_ledger_id="LEDGER_12345678-1234-4234-8234-1234567890ab",
        parent_state_hash="0" * 64,
        created_at="2026-07-16T23:14:08.123456Z",
        generator_name="test",
        generator_version="1.0"
    )

@pytest.fixture
def valid_intake():
    return {
        "operation": "ADD_RECORD",
        "payload": {"record_id": "REC_000000000001", "content": {}},
        "evidence_refs": [],
        "client_request_id": "test"
    }

def test_successful_canonicalization(valid_intake, valid_context, trust_env):
    canonical = canonicalize_proposal(valid_intake, valid_context, trust_env)
    assert canonical.proposal_hash
    assert canonical.value["proposal_id"] == "PROP_000000000001"
    assert canonical.value["operation"] == "ADD_RECORD"

def test_intake_schema_failure(valid_intake, valid_context, trust_env):
    del valid_intake["operation"]
    with pytest.raises(GateError) as exc:
        canonicalize_proposal(valid_intake, valid_context, trust_env)
    assert "Intake schema validation failed" in str(exc.value)

def test_unsupported_operation(valid_intake, valid_context, trust_env):
    valid_intake["operation"] = "UNKNOWN"
    with pytest.raises(GateError) as exc:
        canonicalize_proposal(valid_intake, valid_context, trust_env)
    assert "Unsupported operation" in str(exc.value)

def test_payload_schema_failure(valid_intake, valid_context, trust_env):
    valid_intake["payload"] = {"wrong": 1}
    with pytest.raises(GateError) as exc:
        canonicalize_proposal(valid_intake, valid_context, trust_env)
    assert "Payload schema validation failed" in str(exc.value)

def test_invalid_timestamp(valid_intake, valid_context, trust_env):
    invalid_context = GateContext(
        proposal_id="PROP_000000000001",
        target_ledger_id="LEDGER_12345678-1234-4234-8234-1234567890ab",
        parent_state_hash="0" * 64,
        created_at="2026-07-16 23:14:08", # Missing T and Z
        generator_name="test",
        generator_version="1.0"
    )
    with pytest.raises(GateError) as exc:
        canonicalize_proposal(valid_intake, invalid_context, trust_env)
    assert "created_at is invalid" in str(exc.value)
