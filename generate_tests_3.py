import pathlib

tests = """
def test_14_payload_tampering_post_gate(tmp_ledger, trust_env):
    expected_state_hash = Path("protocol_vectors/golden_ledger_v1/expected_state_hash.txt").read_text().strip()
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000003", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    intake = receive_untrusted_proposal(raw_bytes)
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", expected_state_hash, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(intake, ctx, trust_env)
    
    # Tamper with the canonical proposal payload after gate
    del proposal.value["payload"]["record_id"]
    # Recompute hash to bypass structural check? The schema validation will fail anyway.
    
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), expected_state_hash, 1)
    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    assert res.status == SubmissionStatus.INVALID_DECISION

def test_15_write_failure_but_actually_succeeded(tmp_ledger, trust_env, monkeypatch):
    import os
    expected_state_hash = Path("protocol_vectors/golden_ledger_v1/expected_state_hash.txt").read_text().strip()
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000003", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    intake = receive_untrusted_proposal(raw_bytes)
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", expected_state_hash, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(intake, ctx, trust_env)
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), expected_state_hash, 1)

    original_fsync = os.fsync
    def mock_fsync(fd):
        # We let the write happen, but fsync throws error
        original_fsync(fd)
        raise OSError("Disk sync failed")
    monkeypatch.setattr(os, "fsync", mock_fsync)
    
    # Since write happened, recovery check in writer should find it and return ACCEPTED_AND_COMMITTED
    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    assert res.status == SubmissionStatus.ACCEPTED_AND_COMMITTED

def test_16_writer_corrupt_ledger_read(tmp_ledger, trust_env, monkeypatch):
    expected_state_hash = Path("protocol_vectors/golden_ledger_v1/expected_state_hash.txt").read_text().strip()
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000003", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    intake = receive_untrusted_proposal(raw_bytes)
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", expected_state_hash, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(intake, ctx, trust_env)
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), expected_state_hash, 1)

    import writer
    def mock_load(path):
        return [] # Return empty ledger
    monkeypatch.setattr(writer, "load_ledger_file", mock_load)

    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    assert res.status == SubmissionStatus.COMMIT_FAILED

def test_17_acquire_on_stale_lock_fails(tmp_ledger, trust_env):
    lock_path = tmp_ledger.parent / (tmp_ledger.name + ".lock")
    lock_path.write_text('{"pid": 99999999, "created_at": "1999-01-01T00:00:00Z", "token": "xyz"}')
    
    expected_state_hash = Path("protocol_vectors/golden_ledger_v1/expected_state_hash.txt").read_text().strip()
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000003", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    intake = receive_untrusted_proposal(raw_bytes)
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", expected_state_hash, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(intake, ctx, trust_env)
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), expected_state_hash, 1)

    # We do NOT run recover_stale_lock here, so normal acquisition fails
    with pytest.raises(RuntimeError):
        commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")

def test_18_write_failure_definitely_failed(tmp_ledger, trust_env, monkeypatch):
    import os
    expected_state_hash = Path("protocol_vectors/golden_ledger_v1/expected_state_hash.txt").read_text().strip()
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000003", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    intake = receive_untrusted_proposal(raw_bytes)
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", expected_state_hash, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(intake, ctx, trust_env)
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), expected_state_hash, 1)

    original_write = os.write
    def mock_write(fd, data):
        raise OSError("Permission denied")
    monkeypatch.setattr(os, "write", mock_write)
    # wait, python's write is on the file object
    # So we patch open
    import builtins
    original_open = builtins.open
    def mock_open(file, mode="r", *args, **kwargs):
        if str(file) == str(tmp_ledger) and "a" in mode:
            raise OSError("Disk write error")
        return original_open(file, mode, *args, **kwargs)
    monkeypatch.setattr(builtins, "open", mock_open)
    
    # Since write threw immediately, it will load ledger and see it's missing the new event
    # Result should be COMMIT_FAILED
    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    assert res.status == SubmissionStatus.COMMIT_FAILED

"""
p = pathlib.Path("tests/boundary/test_hardening.py")
p.write_text(p.read_text() + "\n" + tests)

