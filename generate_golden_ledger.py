import json
import os
from pathlib import Path

from protocol.canonical import compute_event_hash, compute_state_hash, compute_proposal_hash, canonical_json_bytes, compute_bytes_hash
from protocol.parser import parse_secure_json, compute_domain_hash
from protocol.operations import add_record
from protocol.errors import DecisionReason

FIXED_UUID = "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8"
FIXED_TIMESTAMP = "2026-07-16T23:14:08.123456Z"

def generate(out_dir: Path | None = None):
    if out_dir is None:
        out_dir = Path("protocol_vectors/golden_ledger_v1")
        
    out_dir.mkdir(parents=True, exist_ok=True)
    
    props_dir = out_dir / "proposals"
    props_dir.mkdir(parents=True, exist_ok=True)
    
    # Manifest Hash
    manifest_bytes = Path("protocol_manifest.v1.json").read_bytes()
    manifest = parse_secure_json(manifest_bytes)
    manifest_hash = compute_domain_hash("MANIFEST", manifest)
    
    # Genesis
    genesis_state = {
        "schema_version": 1,
        "records": {}
    }
    genesis_state_hash = compute_state_hash(genesis_state)
    
    event_zero = {
        "schema_version": 1,
        "event_id": "EVT_000000000000",
        "sequence": 0,
        "event_type": "GENESIS_CREATED",
        "previous_event_hash": None,
        "parent_state_hash": None,
        "result_state_hash": genesis_state_hash,
        "committed_at": FIXED_TIMESTAMP,
        "ledger_id": FIXED_UUID,
        "protocol": "EDGE_GOVERNANCE",
        "protocol_version": 1,
        "state_schema_version": 1,
        "operation_registry_version": 1,
        "protocol_manifest_hash": manifest_hash,
        "initial_state": genesis_state
    }
    event_zero["event_hash"] = compute_event_hash(event_zero)
    
    # Event One (ADD_RECORD)
    proposal_content = {
        "schema_version": 1,
        "proposal_id": "PROP_000000000001",
        "proposal_hash": "", # Will overwrite
        "target_ledger_id": FIXED_UUID,
        "parent_state_hash": genesis_state_hash,
        "operation": "ADD_RECORD",
        "payload": {
            "record_id": "REC_000000000001",
            "content": {"doc": "First Record!"}
        },
        "evidence_refs": [],
        "created_at": FIXED_TIMESTAMP,
        "generator": {
            "name": "E2E_Demo",
            "version": "1.0.0"
        }
    }
    proposal_hash = compute_proposal_hash(proposal_content)
    proposal_content["proposal_hash"] = proposal_hash
    (props_dir / "PROP_000000000001.json").write_bytes(canonical_json_bytes(proposal_content))
    
    context = {"event_id": "EVT_000000000001"}
    new_state = add_record(genesis_state, proposal_content["payload"], context)
    new_state_hash = compute_state_hash(new_state)
    
    event_one = {
        "schema_version": 1,
        "event_id": "EVT_000000000001",
        "sequence": 1,
        "event_type": "PROPOSAL_ACCEPTED",
        "previous_event_hash": event_zero["event_hash"],
        "parent_state_hash": genesis_state_hash,
        "result_state_hash": new_state_hash,
        "committed_at": FIXED_TIMESTAMP,
        "ledger_id": FIXED_UUID,
        "proposal_id": proposal_content["proposal_id"],
        "proposal_hash": proposal_content["proposal_hash"],
        "operation": proposal_content["operation"],
        "operation_version": 1,
        "normalized_payload": proposal_content["payload"]
    }
    event_one["event_hash"] = compute_event_hash(event_one)
    
    # Event Two (PROPOSAL_REJECTED due to duplicate)
    proposal_two = {
        "schema_version": 1,
        "proposal_id": "PROP_000000000002",
        "proposal_hash": "", 
        "target_ledger_id": FIXED_UUID,
        "parent_state_hash": new_state_hash,
        "operation": "ADD_RECORD",
        "payload": {
            "record_id": "REC_000000000001",
            "content": {"doc": "I am a duplicate"}
        },
        "evidence_refs": [],
        "created_at": FIXED_TIMESTAMP,
        "generator": {
            "name": "E2E_Demo",
            "version": "1.0.0"
        }
    }
    proposal_two_hash = compute_proposal_hash(proposal_two)
    proposal_two["proposal_hash"] = proposal_two_hash
    (props_dir / "PROP_000000000002.json").write_bytes(canonical_json_bytes(proposal_two))
    
    # Deterministic rejection evaluation without calling operation
    reason = DecisionReason.RECORD_ALREADY_EXISTS.value
    
    event_two = {
        "schema_version": 1,
        "event_id": "EVT_000000000002",
        "sequence": 2,
        "event_type": "PROPOSAL_REJECTED",
        "previous_event_hash": event_one["event_hash"],
        "parent_state_hash": new_state_hash,
        "result_state_hash": new_state_hash,
        "committed_at": FIXED_TIMESTAMP,
        "ledger_id": FIXED_UUID,
        "proposal_id": proposal_two["proposal_id"],
        "proposal_hash": proposal_two["proposal_hash"],
        "failed_checks": [reason]
    }
    event_two["event_hash"] = compute_event_hash(event_two)

    # Write events.jsonl
    ledger_file = out_dir / "events.jsonl"
    with ledger_file.open("wb") as f:
        f.write(canonical_json_bytes(event_zero) + b"\n")
        f.write(canonical_json_bytes(event_one) + b"\n")
        f.write(canonical_json_bytes(event_two) + b"\n")
        f.flush()
        os.fsync(f.fileno())
        
    # Write expected state
    (out_dir / "expected_state.json").write_bytes(canonical_json_bytes(new_state))
    (out_dir / "expected_terminal_event_hash.txt").write_text(event_two["event_hash"])
    (out_dir / "expected_state_hash.txt").write_text(new_state_hash)
    
    # Generate fixture manifest
    fixture_files = [
        "events.jsonl",
        "expected_state.json",
        "expected_terminal_event_hash.txt",
        "expected_state_hash.txt",
        "proposals/PROP_000000000001.json",
        "proposals/PROP_000000000002.json"
    ]
    
    manifest_entries = []
    for f_rel in fixture_files:
        f_path = out_dir / f_rel
        raw_bytes = f_path.read_bytes()
        manifest_entries.append({
            "path": f_rel,
            "sha256": compute_bytes_hash(raw_bytes)
        })
        
    fixture_manifest = {
        "fixture_id": "GOLDEN_LEDGER_V1",
        "protocol_manifest_hash": manifest_hash,
        "files": manifest_entries
    }
    
    (out_dir / "fixture_manifest.json").write_bytes(canonical_json_bytes(fixture_manifest))
    print("Golden Ledger generated with fixture manifest.")

if __name__ == "__main__":
    generate()
