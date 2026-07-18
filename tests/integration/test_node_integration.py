import os
import pytest
import json
import uuid
import hashlib
from pathlib import Path
from unittest.mock import patch, MagicMock

import node
from protocol.timestamp import generate_timestamp

def hash_file(path: Path) -> str | None:
    if not path.exists(): return None
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()

@pytest.fixture
def test_ledger(tmp_path):
    ledger = tmp_path / "events.jsonl"
    # init ledger
    args = MagicMock()
    args.ledger = str(ledger)
    node.run_init_subcommand(args)
    return ledger

class MockArgs:
    def __init__(self, ledger, model="test-model", dry_run=False, yes=True):
        self.ledger = str(ledger)
        self.model = model
        self.dry_run = dry_run
        self.yes = yes
        self.command = "run"

@pytest.fixture
def mock_ollama():
    with patch("requests.post") as mock_post:
        yield mock_post

def create_mock_response(body_dict: dict):
    m = MagicMock()
    m.status_code = 200
    m.headers = {}
    m.json.return_value = body_dict
    return m

def test_full_hostile_node(test_ledger, mock_ollama):
    env = node.load_protocol_environment()
    args = MockArgs(test_ledger, yes=True)
    
    # Store initial ledger hash
    initial_hash = hash_file(test_ledger)
    assert initial_hash is not None
    
    # Return XML (Intake boundary failure)
    mock_ollama.return_value = create_mock_response({"response": "<xml>foo</xml>", "done": True, "model": "mock"})
    
    inputs = iter(["Test prompt", "exit"])
    with patch("builtins.input", lambda _: next(inputs)):
        with patch("node.commit_decision") as mock_commit:
            node.run_node_repl(args, env)
            
            # Writer not called
            mock_commit.assert_not_called()
            
            # Ledger SHA-256 unchanged
            assert hash_file(test_ledger) == initial_hash

def test_successful_end_to_end_commit(test_ledger, mock_ollama):
    env = node.load_protocol_environment()
    args = MockArgs(test_ledger, yes=True)
    
    initial_hash = hash_file(test_ledger)
    state_file = test_ledger.parent / "CURRENT_STATE.md"
    assert not state_file.exists()
    
    valid_payload = json.dumps({
        "operation": "ADD_RECORD",
        "payload": {
            "record_id": "REC_123456789012",
            "content": {"data": "test"}
        },
        "evidence_refs": []
    })
    
    mock_ollama.return_value = create_mock_response({"response": valid_payload, "done": True, "model": "mock"})
    inputs = iter(["Create valid record", "exit"])
    
    with patch("builtins.input", lambda _: next(inputs)):
        node.run_node_repl(args, env)
        
    assert hash_file(test_ledger) != initial_hash
    assert state_file.exists()
    
    # Restart and verify replay produces same state hash
    from protocol import load_ledger_file, replay_ledger, compute_state_hash
    events = load_ledger_file(test_ledger)
    state = replay_ledger(events, expected_manifest_hash=env.expected_manifest_hash)
    assert events[-1]["result_state_hash"] == compute_state_hash(state)
    assert events[-1]["operation_version"] == 1

def test_dry_run_invariant(test_ledger, mock_ollama):
    env = node.load_protocol_environment()
    args = MockArgs(test_ledger, dry_run=True, yes=False)
    
    initial_hash = hash_file(test_ledger)
    state_file = test_ledger.parent / "CURRENT_STATE.md"
    
    valid_payload = json.dumps({
        "operation": "ADD_RECORD",
        "payload": {
            "record_id": "REC_123456789013",
            "content": {"data": "test_dry_run"}
        },
        "evidence_refs": []
    })
    
    mock_ollama.return_value = create_mock_response({"response": valid_payload, "done": True, "model": "mock"})
    inputs = iter(["Dry run test", "exit"])
    
    with patch("builtins.input", lambda _: next(inputs)):
        with patch("node.commit_decision") as mock_commit:
            node.run_node_repl(args, env)
            mock_commit.assert_not_called()
    
    # Ledger unchanged
    assert hash_file(test_ledger) == initial_hash
    # CURRENT_STATE.md unchanged (still doesn't exist)
    assert not state_file.exists()
