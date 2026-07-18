import json
from pathlib import Path
import pytest

from generate_golden_ledger import generate
from protocol.replay import load_ledger_file, replay_ledger
from protocol.canonical import compute_state_hash
from protocol.parser import parse_secure_json, compute_domain_hash

def test_golden_fixture_byte_reproduction(tmp_path: Path):
    """
    Test that the golden fixture can be reproduced byte-for-byte in an empty directory,
    ensuring no stale output dependencies.
    """
    generate(out_dir=tmp_path)
    
    source_dir = Path("protocol_vectors/golden_ledger_v1")
    
    # 1. Compare total file count
    generated_files = sorted(f for f in tmp_path.rglob("*") if f.is_file())
    source_files = sorted(f for f in source_dir.rglob("*") if f.is_file())
    
    assert len(generated_files) == len(source_files), "Mismatch in file count"
    
    # 2. Compare raw bytes for each file
    for gen_file in generated_files:
        rel_path = gen_file.relative_to(tmp_path)
        src_file = source_dir / rel_path
        
        assert src_file.exists(), f"Source file {rel_path} does not exist"
        assert gen_file.read_bytes() == src_file.read_bytes(), f"Byte mismatch for {rel_path}"

def test_golden_fixture_semantics():
    """
    Test that the golden fixture possesses all expected semantic invariants during replay.
    """
    source_dir = Path("protocol_vectors/golden_ledger_v1")
    
    # Load trusted manifest hash
    manifest = parse_secure_json(Path("protocol_manifest.v1.json").read_bytes())
    manifest_hash = compute_domain_hash("MANIFEST", manifest)
    
    # 1. Load and replay ledger
    events = load_ledger_file(source_dir / "events.jsonl")
    terminal_state = replay_ledger(events, expected_manifest_hash=manifest_hash)
    
    # 2. Check Expected State equality
    expected_state = parse_secure_json((source_dir / "expected_state.json").read_bytes())
    assert terminal_state == expected_state, "Terminal state differs from expected_state.json"
    
    # 3. Check Expected State Hash equality
    computed_state_hash = compute_state_hash(terminal_state)
    expected_state_hash = (source_dir / "expected_state_hash.txt").read_text().strip()
    assert computed_state_hash == expected_state_hash, "State hash mismatch"
    
    # 4. Check Terminal Event Hash equality
    terminal_event_hash = events[-1]["event_hash"]
    expected_terminal_event_hash = (source_dir / "expected_terminal_event_hash.txt").read_text().strip()
    assert terminal_event_hash == expected_terminal_event_hash, "Terminal event hash mismatch"
    
    # 5. Check Rejected Event explicitly (sequence 2)
    rejected_event = events[2]
    assert rejected_event["event_type"] == "PROPOSAL_REJECTED"
    assert rejected_event["result_state_hash"] == rejected_event["parent_state_hash"]
    assert "RECORD_ALREADY_EXISTS" in rejected_event["failed_checks"]
