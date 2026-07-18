import pytest
import json

from protocol.policy import evaluate_proposal, DecisionOutcome, VerifiedStateSnapshot
from protocol.errors import DecisionReason
from protocol.gate import canonicalize_proposal, GateContext
from protocol.adapter import receive_untrusted_proposal

def test_accepted_decision(trust_env):
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000001", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    intake = receive_untrusted_proposal(raw_bytes)
    
    ctx = GateContext(
        proposal_id="PROP_000000000001",
        target_ledger_id="LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8",
        parent_state_hash="0"*64,
        created_at="2026-07-16T23:14:08.123456Z",
        generator_name="test",
        generator_version="1.0"
    )
    prop = canonicalize_proposal(intake, ctx, trust_env)
    decision = evaluate_proposal(prop, VerifiedStateSnapshot({}, "0"*64))
    
    assert decision.outcome == DecisionOutcome.ACCEPTED
    assert not decision.reasons
    assert decision.evaluated_parent_state_hash == "0"*64

def test_rejected_decision_record_exists(trust_env):
    raw_bytes = json.dumps({"operation": "ADD_RECORD", "payload": {"record_id": "REC_000000000001", "content": {}}, "evidence_refs": [], "client_request_id": "req"}).encode("utf-8")
    intake = receive_untrusted_proposal(raw_bytes)
    
    ctx = GateContext(
        proposal_id="PROP_000000000001",
        target_ledger_id="LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8",
        parent_state_hash="0"*64,
        created_at="2026-07-16T23:14:08.123456Z",
        generator_name="test",
        generator_version="1.0"
    )
    prop = canonicalize_proposal(intake, ctx, trust_env)
    
    current_state = {"records": {"REC_000000000001": {}}}
    decision = evaluate_proposal(prop, VerifiedStateSnapshot(current_state, "0"*64))
    
    assert decision.outcome == DecisionOutcome.REJECTED
    assert DecisionReason.RECORD_ALREADY_EXISTS in decision.reasons
    assert decision.evaluated_parent_state_hash == "0"*64
