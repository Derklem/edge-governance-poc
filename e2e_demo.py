import json
from pathlib import Path

from protocol.canonical import compute_state_hash, canonical_json_bytes
from protocol.replay import load_ledger_file, replay_ledger
from protocol.errors import ProtocolError

def run_demos():
    print("=== Protocol V1 RC1 Verification Demos ===\n")
    golden_dir = Path("protocol_vectors/golden_ledger_v1")
    ledger_path = golden_dir / "events.jsonl"
    
    # 1. Golden Path
    print("1. Testing Golden Path (Happy Path Execution)...")
    events = load_ledger_file(ledger_path)
    final_state = replay_ledger(events)
    final_state_hash = compute_state_hash(final_state)
    expected_state_hash = (golden_dir / "expected_state_hash.txt").read_text().strip()
    
    if final_state_hash == expected_state_hash:
        print(f"   [SUCCESS] Replay produced expected canonical state: {final_state_hash}")
    else:
        print("   [FAILURE] State hash mismatch in Golden Path")
        return
        
    # 2. Rejected Path
    print("\n2. Testing Rejected Path (State remains unchanged)...")
    # We will simulate appending a PROPOSAL_REJECTED event to the end of the chain
    last_event = events[-1]
    rejected_event = {
        "schema_version": 1,
        "event_id": "EVT_000000000002",
        "sequence": 2,
        "event_type": "PROPOSAL_REJECTED",
        "previous_event_hash": last_event["event_hash"],
        "parent_state_hash": final_state_hash,
        "result_state_hash": final_state_hash, # Unchanged!
        "committed_at": last_event["committed_at"],
        "ledger_id": last_event["ledger_id"],
        "proposal_id": "PROP_000000000002",
        "proposal_hash": "a" * 64,
        "failed_checks": ["POLICY_VIOLATION"]
    }
    from protocol.canonical import compute_event_hash
    rejected_event["event_hash"] = compute_event_hash(rejected_event)
    
    rejected_events = events + [rejected_event]
    try:
        rejected_state = replay_ledger(rejected_events)
        if compute_state_hash(rejected_state) == final_state_hash:
            print("   [SUCCESS] Rejected proposal correctly left state unchanged.")
        else:
            print("   [FAILURE] State mutated during rejected event.")
    except Exception as e:
        print(f"   [FAILURE] Error replaying rejected event: {e}")
        
    # 3. Tamper Path
    print("\n3. Testing Tamper Path (One byte mutation)...")
    raw_ledger = ledger_path.read_bytes()
    
    # Flip one bit in the middle of the JSON string somewhere in the payload
    # Find the index of "First Record!" and change the '!' to '?'
    target_idx = raw_ledger.find(b"First Record!")
    if target_idx == -1:
        print("   [FAILURE] Could not find target bytes to tamper")
        return
        
    tampered_ledger = raw_ledger[:target_idx + 12] + b"?" + raw_ledger[target_idx + 13:]
    
    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir) / "tampered.jsonl"
        tmp_path.write_bytes(tampered_ledger)
        
        try:
            tampered_events = load_ledger_file(tmp_path)
            replay_ledger(tampered_events)
            print("   [FAILURE] Tampered ledger was successfully replayed. This is a vulnerability!")
        except ProtocolError as e:
            print(f"   [SUCCESS] Tamper detected! Protocol enforced failure: {e.code}")

if __name__ == "__main__":
    run_demos()
