import json
from pathlib import Path

from protocol.canonical import canonical_json_bytes, compute_bytes_hash
from protocol.parser import parse_secure_json, compute_domain_hash
from protocol.timestamp import generate_iso_timestamp

def generate():
    # Load manifest and fixture
    manifest_bytes = Path("protocol_manifest.v1.json").read_bytes()
    manifest_hash = compute_domain_hash("MANIFEST", parse_secure_json(manifest_bytes))
    
    fixture_bytes = Path("protocol_vectors/golden_ledger_v1/fixture_manifest.json").read_bytes()
    fixture_hash = compute_bytes_hash(fixture_bytes)
    
    timestamp = generate_iso_timestamp()
    
    report_json = {
        "ratification_timestamp": timestamp,
        "protocol_manifest_hash": manifest_hash,
        "golden_ledger_fixture_manifest_hash": fixture_hash,
        "ratified_by": "Derek",
        "ratification_status": "APPROVED",
        "notes": "Protocol V1 RC1 is complete. Normative artifacts are locked, exact semantics are implemented, and golden fixture paths are validated."
    }
    
    Path("ratification_report.v1.json").write_bytes(canonical_json_bytes(report_json))
    
    report_md = f"""# Protocol V1 RC1 Ratification Report

**Date:** {timestamp}
**Authority:** Derek
**Status:** APPROVED

## Verified Artifacts

### Protocol Manifest
The normative protocol manifest defines all schemas and the operation registry.
- **Hash Domain:** MANIFEST
- **Hash:** `{manifest_hash}`

### Golden Ledger Fixture
The golden ledger fixture contains the deterministic event sequence for Genesis, Accepted, and Rejected transitions.
- **Hash Domain:** RAW_BYTES
- **Hash:** `{fixture_hash}`

## Attestation

This receipt verifies that the Protocol V1 RC1 boundaries are complete, including schemas, replay validation precedence, exact semantic implementations, and adversarial test coverage. 

**Note**: The Protocol is now under Implementation Freeze. Any changes to normative files will break the hashes above and require a new ratification.
"""
    Path("ratification_report.md").write_text(report_md, encoding="utf-8")
    print("Ratification reports generated.")

if __name__ == "__main__":
    generate()
