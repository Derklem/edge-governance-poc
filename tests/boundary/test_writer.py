import pytest
import shutil
from pathlib import Path

from protocol.writer import commit_decision, VerifiedProtocolEnvironment, SubmissionStatus
from protocol.policy import evaluate_proposal, VerifiedStateSnapshot
from protocol.gate import canonicalize_proposal, GateContext
from protocol.parser import parse_secure_json, compute_domain_hash
from protocol.adapter import receive_untrusted_proposal
import json
from protocol.canonical import canonical_json_bytes

@pytest.fixture
def tmp_ledger(tmp_path):
    source = Path("protocol_vectors/golden_ledger_v1/events.jsonl")
    target = tmp_path / "events.jsonl"
    shutil.copy(source, target)
    return target

def test_successful_commit(tmp_ledger, trust_env):
    expected_state_hash = Path("protocol_vectors/golden_ledger_v1/expected_state_hash.txt").read_text().strip()
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000003", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    intake = receive_untrusted_proposal(raw_bytes)
    
    ctx = GateContext(
        proposal_id="PROP_000000000003",
        target_ledger_id="LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8",
        parent_state_hash=expected_state_hash,
        created_at="2026-07-16T23:14:08.123456Z",
        generator_name="test",
        generator_version="1.0"
    )
    proposal = canonicalize_proposal(intake, ctx, trust_env)
    
    decision = evaluate_proposal(proposal, VerifiedStateSnapshot({}, expected_state_hash))
    
    result = commit_decision(
        decision=decision,
        ledger_path=tmp_ledger,
        trust=trust_env,
        clock=lambda: "2026-07-16T23:14:08.123456Z",
        id_allocator=lambda seq: f"EVT_{seq:012d}"
    )
    
    assert result.status == SubmissionStatus.ACCEPTED_AND_COMMITTED
    assert result.committed_event_id == "EVT_000000000003"
    assert result.committed_event_hash is not None

def test_stale_decision(tmp_ledger, trust_env):
    expected_state_hash = Path("protocol_vectors/golden_ledger_v1/expected_state_hash.txt").read_text().strip()
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000003", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    intake = receive_untrusted_proposal(raw_bytes)
    
    # We bind the gate proposal to the correct target, but the wrong parent_state_hash
    ctx = GateContext(
        proposal_id="PROP_000000000003",
        target_ledger_id="LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8",
        parent_state_hash=("1"*64),
        created_at="2026-07-16T23:14:08.123456Z",
        generator_name="test",
        generator_version="1.0"
    )
    proposal = canonicalize_proposal(intake, ctx, trust_env)
    
    # Evaluate produces a stale decision bound to stale_hash
    decision = evaluate_proposal(proposal, VerifiedStateSnapshot({}, ("1"*64)))
    
    result = commit_decision(
        decision=decision,
        ledger_path=tmp_ledger,
        trust=trust_env,
        clock=lambda: "2026-07-16T23:14:08.123456Z",
        id_allocator=lambda seq: f"EVT_{seq:012d}"
    )
    
    assert result.status == SubmissionStatus.STALE_DECISION
    assert result.retryable is True
