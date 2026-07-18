import json
from pathlib import Path
import pytest
import copy

from protocol.replay import replay_ledger, load_ledger_file
from protocol.errors import ProtocolError, ErrorCode
from protocol.canonical import compute_event_hash, canonical_json_bytes
from protocol.parser import parse_secure_json, compute_domain_hash

@pytest.fixture
def golden_events():
    return load_ledger_file(Path("protocol_vectors/golden_ledger_v1/events.jsonl"))

@pytest.fixture
def manifest_hash():
    manifest = parse_secure_json(Path("protocol_manifest.v1.json").read_bytes())
    return compute_domain_hash("MANIFEST", manifest)

# --- Ledger Byte/Canonical Checks ---

def test_ledger_partial_final_line(tmp_path, golden_events):
    p = tmp_path / "events.jsonl"
    p.write_bytes(canonical_json_bytes(golden_events[0])) # no trailing \n
    with pytest.raises(ProtocolError) as exc:
        load_ledger_file(p)
    assert exc.value.code == ErrorCode.LEDGER_PARTIAL_FINAL_LINE

def test_ledger_blank_line(tmp_path, golden_events):
    p = tmp_path / "events.jsonl"
    p.write_bytes(canonical_json_bytes(golden_events[0]) + b"\n\n")
    with pytest.raises(ProtocolError) as exc:
        load_ledger_file(p)
    assert exc.value.code == ErrorCode.LEDGER_BLANK_LINE

def test_ledger_not_canonical(tmp_path, golden_events):
    p = tmp_path / "events.jsonl"
    # insert extra space
    bad_bytes = canonical_json_bytes(golden_events[0]).replace(b'":', b'": ') + b"\n"
    p.write_bytes(bad_bytes)
    with pytest.raises(ProtocolError) as exc:
        load_ledger_file(p)
    assert exc.value.code == ErrorCode.LEDGER_EVENT_NOT_CANONICAL

# --- Replay Precedence Checks ---

def test_protocol_manifest_hash_mismatch(golden_events):
    with pytest.raises(ProtocolError) as exc:
        replay_ledger(golden_events, expected_manifest_hash="bad_hash")
    assert exc.value.code == ErrorCode.PROTOCOL_MANIFEST_HASH_MISMATCH

def test_protocol_id_unsupported(golden_events, manifest_hash):
    # This will fail schema validation first because of const!
    golden_events[0]["protocol"] = "WRONG_PROTOCOL"
    with pytest.raises(ProtocolError) as exc:
        replay_ledger(golden_events, expected_manifest_hash=manifest_hash)
    assert exc.value.code == ErrorCode.EVENT_SCHEMA_INVALID

def test_protocol_version_unsupported(golden_events, manifest_hash):
    # This will fail schema validation first because of const!
    golden_events[0]["protocol_version"] = 999
    with pytest.raises(ProtocolError) as exc:
        replay_ledger(golden_events, expected_manifest_hash=manifest_hash)
    assert exc.value.code == ErrorCode.EVENT_SCHEMA_INVALID

def test_sequence_discontinuity(golden_events, manifest_hash):
    golden_events[1]["sequence"] = 2
    with pytest.raises(ProtocolError) as exc:
        replay_ledger(golden_events, expected_manifest_hash=manifest_hash)
    assert exc.value.code == ErrorCode.LEDGER_SEQUENCE_DISCONTINUITY

def test_ledger_id_mismatch(golden_events, manifest_hash):
    golden_events[1]["ledger_id"] = "LEDGER_00000000-0000-4000-8000-000000000000"
    with pytest.raises(ProtocolError) as exc:
        replay_ledger(golden_events, expected_manifest_hash=manifest_hash)
    assert exc.value.code == ErrorCode.LEDGER_ID_MISMATCH

def test_previous_event_hash_mismatch(golden_events, manifest_hash):
    golden_events[1]["previous_event_hash"] = "0" * 64
    with pytest.raises(ProtocolError) as exc:
        replay_ledger(golden_events, expected_manifest_hash=manifest_hash)
    assert exc.value.code == ErrorCode.PREVIOUS_EVENT_HASH_MISMATCH

def test_event_hash_mismatch(golden_events, manifest_hash):
    golden_events[1]["result_state_hash"] = "0" * 64
    # We do NOT recompute event hash, so the event hash itself will fail first!
    with pytest.raises(ProtocolError) as exc:
        replay_ledger(golden_events, expected_manifest_hash=manifest_hash)
    assert exc.value.code == ErrorCode.EVENT_HASH_MISMATCH

def test_parent_state_hash_mismatch(golden_events, manifest_hash):
    golden_events[1]["parent_state_hash"] = "0" * 64
    golden_events[1]["event_hash"] = compute_event_hash(golden_events[1])
    with pytest.raises(ProtocolError) as exc:
        replay_ledger(golden_events, expected_manifest_hash=manifest_hash)
    assert exc.value.code == ErrorCode.PARENT_STATE_HASH_MISMATCH

def test_result_state_hash_mismatch(golden_events, manifest_hash):
    golden_events[1]["result_state_hash"] = "0" * 64
    golden_events[1]["event_hash"] = compute_event_hash(golden_events[1])
    with pytest.raises(ProtocolError) as exc:
        replay_ledger(golden_events, expected_manifest_hash=manifest_hash)
    assert exc.value.code == ErrorCode.RESULT_STATE_HASH_MISMATCH

def test_operation_unsupported(golden_events, manifest_hash):
    golden_events[1]["operation"] = "UNKNOWN_OP"
    golden_events[1]["event_hash"] = compute_event_hash(golden_events[1])
    with pytest.raises(ProtocolError) as exc:
        replay_ledger(golden_events, expected_manifest_hash=manifest_hash)
    assert exc.value.code == ErrorCode.OPERATION_UNSUPPORTED
