import pathlib

header = """import pytest
import json
import os
from pathlib import Path

from protocol.policy import DecisionOutcome, Decision
from gate import CanonicalProposal, GateContext, canonicalize_proposal
from protocol.writer import commit_decision, SubmissionStatus, recover_stale_lock
from protocol.environment import VerifiedProtocolEnvironment, VerifiedOperation
from protocol.parser import parse_secure_json, compute_domain_hash
from protocol.canonical import canonical_json_bytes
from adapter import receive_untrusted_proposal
from protocol.errors import DecisionReason

@pytest.fixture
def tmp_ledger(tmp_path):
    import shutil
    source = Path("protocol_vectors/golden_ledger_v1/events.jsonl")
    target = tmp_path / "events.jsonl"
    shutil.copy(source, target)
    return target

def create_valid_intake():
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000003", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    return receive_untrusted_proposal(raw_bytes)

def get_expected_state_hash():
    return Path("protocol_vectors/golden_ledger_v1/expected_state_hash.txt").read_text().strip()

"""

tests = """
def test_01_forged_proposal_hash_rejected(tmp_ledger, trust_env):
    proposal_dict = {
        "schema_version": 1,
        "proposal_id": "PROP_000000000003",
        "target_ledger_id": "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8",
        "parent_state_hash": ("2"*64),
        "operation": "ADD_RECORD",
        "payload": {"record_id": "REC_000000000003", "content": {}},
        "evidence_refs": [],
        "created_at": "2026-07-16T23:14:08.123456Z",
        "generator": {"name": "test", "version": "1.0"},
        "proposal_hash": "valid_embedded_hash_not_checked_here"
    }
    proposal = CanonicalProposal(
        canonical_bytes=canonical_json_bytes(proposal_dict),
        proposal_hash="forged_hash"
    )
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), ("2"*64), 1)
    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    assert res.status == SubmissionStatus.INVALID_DECISION

def test_02_forged_decision_outcome(tmp_ledger, trust_env):
    h = get_expected_state_hash()
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", h, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    
    # We use a payload that violates policy: record already exists
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000001", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    proposal = canonicalize_proposal(receive_untrusted_proposal(raw_bytes), ctx, trust_env)
    
    # Policy says REJECTED because record exists. Forged decision says ACCEPTED.
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), h, 1)
    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    assert res.status == SubmissionStatus.INVALID_DECISION

def test_03_forged_decision_reasons(tmp_ledger, trust_env):
    h = get_expected_state_hash()
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", h, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000001", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    proposal = canonicalize_proposal(receive_untrusted_proposal(raw_bytes), ctx, trust_env)
    
    # Real outcome is REJECTED with reason RECORD_ALREADY_EXISTS. Forged omits reasons.
    decision = Decision(DecisionOutcome.REJECTED, proposal, (), h, 1)
    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    assert res.status == SubmissionStatus.INVALID_DECISION

def test_04_forged_target_ledger(tmp_ledger, trust_env):
    h = get_expected_state_hash()
    ctx = GateContext("PROP_000000000003", "LEDGER_20e4b8a7-96a1-4328-971c-4b5b7190d64e", h, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(create_valid_intake(), ctx, trust_env)
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), h, 1)
    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    assert res.status == SubmissionStatus.INVALID_DECISION

def test_05_forged_id_allocation(tmp_ledger, trust_env):
    h = get_expected_state_hash()
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", h, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(create_valid_intake(), ctx, trust_env)
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), h, 1)
    with pytest.raises(ValueError, match="Allocator issued non-conformant ID"):
        commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq+10:012d}")

def test_06_commit_indeterminate_on_fsync_crash(tmp_ledger, trust_env, monkeypatch):
    h = get_expected_state_hash()
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", h, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(create_valid_intake(), ctx, trust_env)
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), h, 1)

    import os
    original_fsync = os.fsync
    def mock_fsync(fd):
        # only fail on the append write to events.jsonl, not on the lock file
        import msvcrt
        try:
            # Simple heuristic: if it's the ledger file, fail
            handle = msvcrt.get_osfhandle(fd)
            # just fail all fsyncs that happen during the append phase?
            # actually we can patch the fsync of the specific call or just fail always after a state flag
        except Exception:
            pass
        original_fsync(fd)
    
    # A cleaner way is to patch builtins.open
    import builtins
    original_open = builtins.open
    
    class FailingFileWrapper:
        def __init__(self, f):
            self._f = f
        def write(self, data):
            self._f.write(data)
        def flush(self):
            self._f.flush()
        def fileno(self):
            return self._f.fileno()
        def __enter__(self):
            return self
        def __exit__(self, exc_type, exc_val, exc_tb):
            self._f.close()

    monkeypatch.setattr(os, "fsync", lambda fd: (_ for _ in ()).throw(OSError("Disk full")) if fd != -1 else None)
    
    # the lock acquisition calls os.fsync. We must not fail there!
    # Instead, we can monkeypatch `writer.os.fsync`
    import writer
    def conditional_fsync(fd):
        # We only throw if it's not the lock file. 
        # Actually writer has `os.fsync(fd)` in lock and append.
        raise OSError("Disk sync failed")
    
    # We will just patch writer.os.fsync in writer directly
    # Wait, lock is acquired first. We can count the calls!
    fsync_calls = [0]
    def counted_fsync(fd):
        fsync_calls[0] += 1
        if fsync_calls[0] == 2:
            raise OSError("Disk full")
        original_fsync(fd)
    monkeypatch.setattr(writer.os, "fsync", counted_fsync)
    
    import writer
    def mock_load(path):
        raise ValueError("Corrupt file")
    monkeypatch.setattr(writer, "load_ledger_file", mock_load)

    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    assert res.status == SubmissionStatus.COMMIT_INDETERMINATE

def test_07_invalid_clock(tmp_ledger, trust_env):
    h = get_expected_state_hash()
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", h, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(create_valid_intake(), ctx, trust_env)
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), h, 1)

    from protocol.errors import ProtocolError
    with pytest.raises(ProtocolError):
        commit_decision(decision, tmp_ledger, trust_env, lambda: "invalid_time", lambda seq: f"EVT_{seq:012d}")

def test_08_lock_acquisition_failure(tmp_ledger, trust_env):
    lock_path = tmp_ledger.parent / (tmp_ledger.name + ".lock")
    lock_path.write_text("{}")
    
    h = get_expected_state_hash()
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", h, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(create_valid_intake(), ctx, trust_env)
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), h, 1)

    with pytest.raises(TimeoutError):
        # Use a short timeout for tests
        import writer
        writer.commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")

def test_09_lock_recovery(tmp_ledger):
    lock_path = tmp_ledger.parent / (tmp_ledger.name + ".lock")
    lock_path.write_text('{"pid": 99999999, "created_at": "1999-01-01T00:00:00Z", "token": "xyz"}')
    assert recover_stale_lock(lock_path, "xyz") is True
    assert not lock_path.exists()

def test_10_lock_recovery_invalid_token(tmp_ledger):
    lock_path = tmp_ledger.parent / (tmp_ledger.name + ".lock")
    lock_path.write_text('{"pid": 99999999, "created_at": "1999-01-01T00:00:00Z", "token": "xyz"}')
    with pytest.raises(ValueError, match="Invalid recovery token"):
        recover_stale_lock(lock_path, "abc")
    assert lock_path.exists()

def test_11_pre_flight_replay_fails(tmp_ledger, trust_env, monkeypatch):
    h = get_expected_state_hash()
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", h, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(create_valid_intake(), ctx, trust_env)
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), h, 1)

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
    h = get_expected_state_hash()
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000001", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    intake = receive_untrusted_proposal(raw_bytes)
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", h, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(intake, ctx, trust_env)
    decision = Decision(DecisionOutcome.REJECTED, proposal, (DecisionReason.RECORD_ALREADY_EXISTS,), h, 1)
    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    
    assert res.status == SubmissionStatus.POLICY_REJECTED_AND_COMMITTED
    lines = Path(tmp_ledger).read_text().strip().split("\\n")
    last_event = json.loads(lines[-1])
    assert last_event["event_type"] == "PROPOSAL_REJECTED"
    assert "RECORD_ALREADY_EXISTS" in last_event["failed_checks"]

def test_13_forged_canonical_proposal_hash(tmp_ledger, trust_env):
    h = get_expected_state_hash()
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", h, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    
    # We bypass gate to construct an invalid CanonicalProposal with tampered inner payload
    proposal_dict = {
        "schema_version": 99,  # tampered
        "proposal_id": "PROP_000000000003",
        "target_ledger_id": "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8",
        "parent_state_hash": h,
        "operation": "ADD_RECORD",
        "payload": {"record_id": "REC_000000000003", "content": {}},
        "evidence_refs": [],
        "created_at": "2026-07-16T23:14:08.123456Z",
        "generator": {"name": "test", "version": "1.0"},
        "proposal_hash": "valid_embedded_hash_not_checked_here"
    }
    proposal = CanonicalProposal(
        canonical_bytes=canonical_json_bytes(proposal_dict),
        proposal_hash=compute_proposal_hash(proposal_dict)
    )
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), h, 1)
    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    assert res.status == SubmissionStatus.INVALID_DECISION

def test_14_payload_tampering_post_gate(tmp_ledger, trust_env):
    h = get_expected_state_hash()
    proposal_dict = {
        "schema_version": 1,
        "proposal_id": "PROP_000000000003",
        "target_ledger_id": "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8",
        "parent_state_hash": h,
        "operation": "ADD_RECORD",
        "payload": {"missing_record_id": "REC_000000000003"}, # tampered
        "evidence_refs": [],
        "created_at": "2026-07-16T23:14:08.123456Z",
        "generator": {"name": "test", "version": "1.0"},
        "proposal_hash": "valid_embedded_hash_not_checked_here"
    }
    proposal = CanonicalProposal(
        canonical_bytes=canonical_json_bytes(proposal_dict),
        proposal_hash=compute_proposal_hash(proposal_dict)
    )
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), h, 1)
    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    assert res.status == SubmissionStatus.INVALID_DECISION

def test_15_write_failure_but_actually_succeeded(tmp_ledger, trust_env, monkeypatch):
    h = get_expected_state_hash()
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", h, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(create_valid_intake(), ctx, trust_env)
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), h, 1)

    import os
    original_fsync = os.fsync
    import writer
    fsync_calls = [0]
    def counted_fsync(fd):
        fsync_calls[0] += 1
        original_fsync(fd)
        if fsync_calls[0] == 2:
            raise OSError("Disk sync failed after write succeeded")
    monkeypatch.setattr(writer.os, "fsync", counted_fsync)
    
    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    assert res.status == SubmissionStatus.ACCEPTED_AND_COMMITTED

def test_16_writer_corrupt_ledger_read(tmp_ledger, trust_env, monkeypatch):
    h = get_expected_state_hash()
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", h, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(create_valid_intake(), ctx, trust_env)
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), h, 1)

    import writer
    def mock_load(path):
        return [] # Return empty ledger
    monkeypatch.setattr(writer, "load_ledger_file", mock_load)

    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    assert res.status == SubmissionStatus.COMMIT_FAILED

def test_17_acquire_on_stale_lock_fails(tmp_ledger, trust_env):
    lock_path = tmp_ledger.parent / (tmp_ledger.name + ".lock")
    lock_path.write_text('{"pid": 99999999, "created_at": "1999-01-01T00:00:00Z", "token": "xyz"}')
    
    h = get_expected_state_hash()
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", h, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(create_valid_intake(), ctx, trust_env)
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), h, 1)

    # We do NOT run recover_stale_lock here, so normal acquisition fails
    with pytest.raises(TimeoutError):
        import writer
        writer.commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")

def test_18_write_failure_definitely_failed(tmp_ledger, trust_env, monkeypatch):
    h = get_expected_state_hash()
    ctx = GateContext("PROP_000000000003", "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8", h, "2026-07-16T23:14:08.123456Z", "test", "1.0")
    proposal = canonicalize_proposal(create_valid_intake(), ctx, trust_env)
    decision = Decision(DecisionOutcome.ACCEPTED, proposal, (), h, 1)

    import builtins
    original_open = builtins.open
    def mock_open(file, mode="r", *args, **kwargs):
        if str(file) == str(tmp_ledger) and "ab" in mode:
            raise OSError("Disk write error")
        return original_open(file, mode, *args, **kwargs)
    monkeypatch.setattr(builtins, "open", mock_open)
    
    res = commit_decision(decision, tmp_ledger, trust_env, lambda: "2026-07-16T23:14:08.123456Z", lambda seq: f"EVT_{seq:012d}")
    assert res.status == SubmissionStatus.COMMIT_FAILED

"""
p = pathlib.Path("tests/boundary/test_hardening.py")
p.write_text(header + tests)

