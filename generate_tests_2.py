import pathlib

tests = """
def test_11_pre_flight_replay_fails(tmp_ledger, trust_env, monkeypatch):
    expected_state_hash = Path("protocol_vectors/golden_ledger_v1/expected_state_hash.txt").read_text().strip()
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000003", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    intake = receive_untrusted_proposal(raw_bytes)
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", expected_state_hash, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(intake, ctx, trust_env)
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), expected_state_hash, 1)

    import writer
    original_replay = writer.replay_ledger
    def mock_replay(events, expected_manifest_hash):
        if len(events) > 2:
            raise ValueError("Pre-flight failure!")
        return original_replay(events, expected_manifest_hash)

    monkeypatch.setattr(writer, "replay_ledger", mock_replay)
    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    assert res.status == SubmissionStatus.INVALID_DECISION

def test_12_commit_rejected_decision(tmp_ledger, trust_env):
    expected_state_hash = Path("protocol_vectors/golden_ledger_v1/expected_state_hash.txt").read_text().strip()
    # We use a payload that violates policy: record already exists
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000001", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    intake = receive_untrusted_proposal(raw_bytes)
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", expected_state_hash, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(intake, ctx, trust_env)
    
    # Policy says REJECTED because record exists.
    from protocol.errors import DecisionReason
    decision = Decision(DecisionOutcome.REJECTED, proposal, (DecisionReason.RECORD_ALREADY_EXISTS,), expected_state_hash, 1)
    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    
    assert res.status == SubmissionStatus.POLICY_REJECTED_AND_COMMITTED
    
    # Verify the event on disk
    events = parse_secure_json(Path(tmp_ledger).read_bytes())
    assert type(events) == dict
    # Wait, events.jsonl is jsonl!
    lines = Path(tmp_ledger).read_text().strip().split("\\n")
    last_event = json.loads(lines[-1])
    assert last_event["event_type"] == "PROPOSAL_REJECTED"
    assert "RECORD_ALREADY_EXISTS" in last_event["failed_checks"]

def test_13_forged_canonical_proposal_hash(tmp_ledger, trust_env):
    expected_state_hash = Path("protocol_vectors/golden_ledger_v1/expected_state_hash.txt").read_text().strip()
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000003", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    intake = receive_untrusted_proposal(raw_bytes)
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", expected_state_hash, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    
    proposal = canonicalize_proposal(intake, ctx, trust_env)
    # Tamper with canonical proposal structure directly
    proposal.value["schema_version"] = 99
    
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), expected_state_hash, 1)
    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    # Will fail gate validation during _verify_canonical_proposal
    assert res.status == SubmissionStatus.INVALID_DECISION

"""
p = pathlib.Path("tests/boundary/test_hardening.py")
p.write_text(p.read_text() + "\n" + tests)

