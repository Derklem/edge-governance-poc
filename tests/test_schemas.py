import json
from pathlib import Path

import jsonschema
import pytest

def load_schema(name: str) -> dict:
    path = Path(f"protocol/schemas/{name}.schema.json")
    return json.loads(path.read_text("utf-8"))

def validate(instance: dict, schema: dict):
    jsonschema.validate(instance=instance, schema=schema)

def test_state_schema():
    schema = load_schema("state")
    
    # Positive
    valid_state = {
        "schema_version": 1,
        "records": {
            "REC_123456789012": {
                "record_id": "REC_123456789012",
                "content": {"some": "data"},
                "created_by_event": "EVT_123456789012"
            }
        }
    }
    validate(valid_state, schema)
    
    # Negative: extra field
    with pytest.raises(jsonschema.ValidationError):
        bad_state = valid_state.copy()
        bad_state["unknown_field"] = "x"
        validate(bad_state, schema)
        
    # Negative: bad record ID
    with pytest.raises(jsonschema.ValidationError):
        bad_state = valid_state.copy()
        bad_state["records"] = {
            "REC_123": {
                "record_id": "REC_123",
                "content": {},
                "created_by_event": "EVT_123456789012"
            }
        }
        validate(bad_state, schema)


def test_proposal_schema():
    schema = load_schema("proposal")
    
    valid = {
        "schema_version": 1,
        "proposal_id": "PROP_123456789012",
        "proposal_hash": "b" * 64,
        "target_ledger_id": "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8",
        "parent_state_hash": "a" * 64,
        "operation": "ADD_RECORD",
        "payload": {},
        "evidence_refs": [],
        "created_at": "2026-07-16T23:14:08.123456Z",
        "generator": {
            "name": "Agent_001",
            "version": "1.0.0"
        }
    }
    validate(valid, schema)
    
    # Negative: invalid date format
    with pytest.raises(jsonschema.ValidationError):
        bad = valid.copy()
        bad["created_at"] = "2026-07-16 23:14:08"
        validate(bad, schema)


def test_transaction_schema():
    schema = load_schema("transaction")
    
    valid = {
        "schema_version": 1,
        "transaction_id": "TXN_123456789012",
        "status": "STAGED",
        "proposal_id": "PROP_123456789012",
        "proposal_hash": "b" * 64,
        "candidate_event": {},
        "staged_at": "2026-07-16T23:14:08.123456Z"
    }
    # Wait, STAGED is not in the enum anymore. It's RECEIVED, VALIDATED, etc.
    valid["status"] = "RECEIVED"
    validate(valid, schema)
    
    with pytest.raises(jsonschema.ValidationError):
        bad = valid.copy()
        bad["status"] = "UNKNOWN_STATUS"
        validate(bad, schema)


def test_event_schema_genesis():
    schema = load_schema("event")
    
    valid_genesis = {
        "schema_version": 1,
        "event_id": "EVT_000000000000",
        "sequence": 0,
        "event_type": "GENESIS_CREATED",
        "previous_event_hash": None,
        "parent_state_hash": None,
        "result_state_hash": "c" * 64,
        "committed_at": "2026-07-16T23:14:08.123456Z",
        "event_hash": "d" * 64,
        "ledger_id": "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8",
        "protocol": "EDGE_GOVERNANCE",
        "protocol_version": 1,
        "state_schema_version": 1,
        "operation_registry_version": 1,
        "protocol_manifest_hash": "e" * 64,
        "initial_state": {}
    }
    validate(valid_genesis, schema)
    
    # Negative: non-zero sequence for Genesis
    with pytest.raises(jsonschema.ValidationError):
        bad = valid_genesis.copy()
        bad["sequence"] = 1
        validate(bad, schema)

def test_event_schema_accepted():
    schema = load_schema("event")
    
    valid_accepted = {
        "schema_version": 1,
        "event_id": "EVT_000000000001",
        "sequence": 1,
        "event_type": "PROPOSAL_ACCEPTED",
        "previous_event_hash": "a" * 64,
        "parent_state_hash": "b" * 64,
        "result_state_hash": "c" * 64,
        "committed_at": "2026-07-16T23:14:08.123456Z",
        "event_hash": "d" * 64,
        "ledger_id": "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8",
        
        "proposal_id": "PROP_123456789012",
        "proposal_hash": "e" * 64,
        "operation": "ADD_RECORD",
        "operation_version": 1,
        "normalized_payload": {}
    }
    validate(valid_accepted, schema)
    
    # Negative: sequence 0 for accepted
    with pytest.raises(jsonschema.ValidationError):
        bad = valid_accepted.copy()
        bad["sequence"] = 0
        validate(bad, schema)

def test_event_schema_rejected():
    schema = load_schema("event")
    
    valid_rejected = {
        "schema_version": 1,
        "event_id": "EVT_000000000002",
        "sequence": 2,
        "event_type": "PROPOSAL_REJECTED",
        "previous_event_hash": "a" * 64,
        "parent_state_hash": "b" * 64,
        "result_state_hash": "c" * 64,
        "committed_at": "2026-07-16T23:14:08.123456Z",
        "event_hash": "d" * 64,
        "ledger_id": "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8",
        
        "proposal_id": "PROP_123456789012",
        "proposal_hash": "e" * 64,
        "failed_checks": ["JSON_DUPLICATE_KEY"]
    }
    validate(valid_rejected, schema)
    
    # Negative: empty failed_checks
    with pytest.raises(jsonschema.ValidationError):
        bad = valid_rejected.copy()
        bad["failed_checks"] = []
        validate(bad, schema)

def test_event_schema_branch_confusion():
    schema = load_schema("event")
    
    # Try to make a hybrid event
    hybrid = {
        "schema_version": 1,
        "event_id": "EVT_000000000003",
        "sequence": 3,
        "event_type": "PROPOSAL_ACCEPTED", # says accepted
        "previous_event_hash": "a" * 64,
        "parent_state_hash": "b" * 64,
        "result_state_hash": "c" * 64,
        "committed_at": "2026-07-16T23:14:08.123456Z",
        "event_hash": "d" * 64,
        "ledger_id": "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8",
        
        "proposal_id": "PROP_123456789012",
        "proposal_hash": "e" * 64,
        "failed_checks": ["FAILED"] # but has rejected fields
    }
    with pytest.raises(jsonschema.ValidationError):
        validate(hybrid, schema)
