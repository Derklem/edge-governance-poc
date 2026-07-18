import os
import json
import pytest
from pathlib import Path

from protocol.environment import load_protocol_environment
from protocol.replay import load_ledger_file, replay_ledger
from protocol.writer import commit_decision, SubmissionStatus
from protocol.gate import canonicalize_proposal, GateContext
from protocol.policy import evaluate_proposal, VerifiedStateSnapshot
from protocol.adapter import receive_untrusted_proposal
from protocol.canonical import compute_state_hash
from node import allocate_proposal_id, run_init_subcommand

def mock_generate_agent_proposal(prompt, schema):
    record_id = "REC_000000000001" if "Alice" in prompt else "REC_000000000002"
    return {
        "operation": "ADD_RECORD",
        "payload": {
            "record_id": record_id,
            "content": {"name": prompt.split()[-1]}
        },
        "evidence_refs": [],
        "client_request_id": "req"
    }

def simulate_run(ledger_path, env, prompt):
    raw_dict = mock_generate_agent_proposal(prompt, env.intake_schema)
    raw_bytes = json.dumps(raw_dict).encode("utf-8")
    
    intake_dict = receive_untrusted_proposal(raw_bytes)
    
    events = load_ledger_file(ledger_path)
    current_state = replay_ledger(events, expected_manifest_hash=env.expected_manifest_hash)
    head_event = events[-1]
    head_state_hash = compute_state_hash(current_state)
    
    proposal_id = allocate_proposal_id(ledger_path)
    
    ctx = GateContext(
        proposal_id=proposal_id,
        target_ledger_id=head_event["ledger_id"],
        parent_state_hash=head_state_hash,
        created_at="2026-07-16T23:14:08.123456Z",
        generator_name="test",
        generator_version="1.0.0"
    )
    
    canonical_proposal = canonicalize_proposal(intake_dict, ctx, env)
    snapshot = VerifiedStateSnapshot(current_state, head_state_hash)
    decision = evaluate_proposal(canonical_proposal, snapshot)
    
    def clock(): return "2026-07-16T23:14:08.123456Z"
    def alloc(seq): return f"EVT_{seq:012d}"
    
    res = commit_decision(decision, ledger_path, env, clock, alloc)
    assert res.status == SubmissionStatus.ACCEPTED_AND_COMMITTED

def test_full_restart_sequence(tmp_path):
    env = load_protocol_environment()
    ledger_path = tmp_path / "events.jsonl"
    
    import argparse
    args = argparse.Namespace(ledger=str(ledger_path))
    run_init_subcommand(args)
    
    simulate_run(ledger_path, env, "Alice")
    simulate_run(ledger_path, env, "Bob")
    
    events = load_ledger_file(ledger_path)
    state = replay_ledger(events, expected_manifest_hash=env.expected_manifest_hash)
    
    assert "REC_000000000001" in state["records"]
    assert "REC_000000000002" in state["records"]
    assert state["records"]["REC_000000000001"]["content"]["name"] == "Alice"
    assert state["records"]["REC_000000000002"]["content"]["name"] == "Bob"
