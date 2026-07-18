import json
from pathlib import Path

from protocol.canonical import compute_bytes_hash, canonical_json_bytes

NORMATIVE_ARTIFACTS = (
    "PROTOCOL_V1.md",
    "SEMANTICS.md",
    "operation_registry.v1.json",
    "schemas/protocol_manifest.v1.schema.json",
    "schemas/operation_registry.v1.schema.json",
    "schemas/state.schema.json",
    "schemas/proposal.schema.json",
    "schemas/transaction.schema.json",
    "schemas/event.schema.json",
    "schemas/transition_context.v1.schema.json",
    "schemas/operations/add_record.v1.schema.json",
)

def generate_manifest():
    print("Generating Protocol Manifest...")
    
    seen_paths = set()
    artifacts = []
    
    for rel_path in NORMATIVE_ARTIFACTS:
        if rel_path in seen_paths:
            raise ValueError(f"Duplicate path in manifest list: {rel_path}")
        if rel_path.startswith("/") or ".." in rel_path:
            raise ValueError(f"Invalid path in manifest list: {rel_path}")
            
        seen_paths.add(rel_path)
        p = Path(rel_path)
        
        if not p.is_file():
            raise ValueError(f"Missing normative artifact: {rel_path}")
            
        raw_bytes = p.read_bytes()
        sha256_hash = compute_bytes_hash(raw_bytes)
        
        artifacts.append({
            "path": rel_path,
            "sha256": sha256_hash
        })
        
    manifest = {
        "manifest_version": 1,
        "protocol": "EDGE_GOVERNANCE",
        "protocol_version": 1,
        "normative_artifacts": artifacts,
        "reference_implementations": [],
        "conformance_vectors": []
    }
    
    out_path = Path("protocol_manifest.v1.json")
    out_path.write_bytes(canonical_json_bytes(manifest))
    print(f"Manifest written to {out_path} with {len(artifacts)} normative artifacts.")

if __name__ == "__main__":
    generate_manifest()
