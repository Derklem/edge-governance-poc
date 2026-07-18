import pathlib

tests = """
def test_02_forged_decision_outcome(tmp_ledger, trust_env):
    expected_state_hash = Path("protocol_vectors/golden_ledger_v1/expected_state_hash.txt").read_text().strip()
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000001", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    intake = receive_untrusted_proposal(raw_bytes)
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", expected_state_hash, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(intake, ctx, trust_env)
    
    # Policy says REJECTED because record exists. Forged decision says ACCEPTED.
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), expected_state_hash, 1)
    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    assert res.status == SubmissionStatus.INVALID_DECISION

def test_03_forged_decision_reasons(tmp_ledger, trust_env):
    expected_state_hash = Path("protocol_vectors/golden_ledger_v1/expected_state_hash.txt").read_text().strip()
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000001", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    intake = receive_untrusted_proposal(raw_bytes)
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", expected_state_hash, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(intake, ctx, trust_env)
    
    # Real outcome is REJECTED with reason RECORD_ALREADY_EXISTS. Forged omits reasons.
    decision = Decision(DecisionOutcome.REJECTED, proposal, (), expected_state_hash, 1)
    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    assert res.status == SubmissionStatus.INVALID_DECISION

def test_04_forged_target_ledger(tmp_ledger, trust_env):
    expected_state_hash = Path("protocol_vectors/golden_ledger_v1/expected_state_hash.txt").read_text().strip()
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000003", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    intake = receive_untrusted_proposal(raw_bytes)
    # Wrong ledger ID
    ctx = GateContext("PROP_000000000003", "LEDGER_20e4b8a7-96a1-4328-971c-4b5b7190d64e", expected_state_hash, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(intake, ctx, trust_env)
    
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), expected_state_hash, 1)
    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    assert res.status == SubmissionStatus.INVALID_DECISION

def test_05_forged_id_allocation(tmp_ledger, trust_env):
    expected_state_hash = Path("protocol_vectors/golden_ledger_v1/expected_state_hash.txt").read_text().strip()
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000003", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    intake = receive_untrusted_proposal(raw_bytes)
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", expected_state_hash, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(intake, ctx, trust_env)
    
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), expected_state_hash, 1)
    
    with pytest.raises(ValueError, match="Allocator issued non-conformant ID"):
        commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq+10:012d}")

def test_06_commit_indeterminate_on_fsync_crash(tmp_ledger, trust_env, monkeypatch):
    import os
    expected_state_hash = Path("protocol_vectors/golden_ledger_v1/expected_state_hash.txt").read_text().strip()
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000003", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    intake = receive_untrusted_proposal(raw_bytes)
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", expected_state_hash, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(intake, ctx, trust_env)
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), expected_state_hash, 1)

    def mock_fsync(fd):
        raise OSError("Disk full")

    def mock_load(path):
        raise ValueError("Corrupt file")

    monkeypatch.setattr(os, "fsync", mock_fsync)
    
    # We also need to patch load_ledger_file inside writer to fail, simulating corruption,
    # otherwise it checks if append succeeded and returns COMMIT_FAILED.
    import writer
    monkeypatch.setattr(writer, "load_ledger_file", mock_load)

    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    assert res.status == SubmissionStatus.COMMIT_INDETERMINATE

def test_07_invalid_clock(tmp_ledger, trust_env):
    expected_state_hash = Path("protocol_vectors/golden_ledger_v1/expected_state_hash.txt").read_text().strip()
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000003", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    intake = receive_untrusted_proposal(raw_bytes)
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", expected_state_hash, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(intake, ctx, trust_env)
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), expected_state_hash, 1)

    from protocol.errors import ProtocolError
    with pytest.raises(ProtocolError):
        commit_decision(decision, tmp_ledger, trust_env, lambda: "invalid_time", lambda seq: f"EVT_{seq:012d}")

def test_08_lock_acquisition_failure(tmp_ledger, trust_env):
    lock_path = tmp_ledger.parent / (tmp_ledger.name + ".lock")
    lock_path.write_text("{}")
    
    expected_state_hash = Path("protocol_vectors/golden_ledger_v1/expected_state_hash.txt").read_text().strip()
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000003", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    intake = receive_untrusted_proposal(raw_bytes)
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", expected_state_hash, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(intake, ctx, trust_env)
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), expected_state_hash, 1)

    with pytest.raises(RuntimeError, match="Failed to acquire lock"):
        commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")

def test_09_lock_recovery(tmp_ledger):
    lock_path = tmp_ledger.parent / (tmp_ledger.name + ".lock")
    lock_path.write_text('{"pid": 99999999, "created_at": "1999-01-01T00:00:00Z", "token": "xyz"}')
    
    # Recover stale lock with the valid token
    assert recover_stale_lock(lock_path, "xyz") is True
    assert not lock_path.exists()

def test_10_lock_recovery_invalid_token(tmp_ledger):
    lock_path = tmp_ledger.parent / (tmp_ledger.name + ".lock")
    lock_path.write_text('{"pid": 99999999, "created_at": "1999-01-01T00:00:00Z", "token": "xyz"}')
    
    with pytest.raises(ValueError, match="Invalid recovery token"):
        recover_stale_lock(lock_path, "abc")
    assert lock_path.exists()

# Add imports for these tests to work correctly at the top of the file
"""

p = pathlib.Path("tests/boundary/test_hardening.py")
text = p.read_text()
if "import json" not in text:
    text = text.replace("import pytest\n", "import pytest\nimport json\nfrom gate import GateContext, canonicalize_proposal\nfrom adapter import receive_untrusted_proposal\n")
p.write_text(text + "\n" + tests)

