import json
from pathlib import Path
import jsonschema

from protocol.canonical import compute_bytes_hash
from protocol.parser import parse_secure_json
from protocol.errors import ErrorCode, ProtocolError

def verify_manifest(manifest_path: str = "protocol_manifest.v1.json"):
    print(f"Verifying {manifest_path}...")
    
    # 1. Load schema
    schema_path = Path("schemas/protocol_manifest.v1.schema.json")
    if not schema_path.is_file():
        raise ProtocolError(ErrorCode.MANIFEST_SCHEMA_INVALID, "Missing manifest schema")
        
    schema = parse_secure_json(schema_path.read_bytes())
    
    # 2. Load manifest
    m_path = Path(manifest_path)
    if not m_path.is_file():
        raise ProtocolError(ErrorCode.MANIFEST_ARTIFACT_MISSING, "Missing manifest file")
        
    manifest = parse_secure_json(m_path.read_bytes())
    
    # 3. Validate structure
    try:
        jsonschema.validate(instance=manifest, schema=schema)
    except jsonschema.ValidationError as exc:
        raise ProtocolError(
            ErrorCode.MANIFEST_SCHEMA_INVALID,
            f"Manifest structure invalid: {exc}"
        ) from exc
        
    # 4. Verify physical hashes and unique paths
    seen_paths = set()
    
    for section in ("normative_artifacts", "reference_implementations", "conformance_vectors"):
        for artifact in manifest[section]:
            rel_path = artifact["path"]
            
            if rel_path in seen_paths:
                raise ProtocolError(ErrorCode.MANIFEST_DUPLICATE_PATH, f"Duplicate path: {rel_path}")
            if rel_path.startswith("/") or ".." in rel_path:
                raise ProtocolError(ErrorCode.MANIFEST_PATH_INVALID, f"Invalid path: {rel_path}")
                
            seen_paths.add(rel_path)
            
            p = Path(rel_path)
            if not p.exists():
                raise ProtocolError(ErrorCode.MANIFEST_ARTIFACT_MISSING, f"Artifact missing: {rel_path}")
            if not p.is_file():
                raise ProtocolError(ErrorCode.MANIFEST_ARTIFACT_NOT_FILE, f"Artifact not a regular file: {rel_path}")
                
            actual_hash = compute_bytes_hash(p.read_bytes())
            if actual_hash != artifact["sha256"]:
                raise ProtocolError(
                    ErrorCode.MANIFEST_ARTIFACT_HASH_MISMATCH,
                    f"Hash mismatch for {rel_path}: expected {artifact['sha256']}, got {actual_hash}"
                )
                
    print(f"Manifest verification successful. {len(seen_paths)} unique artifacts verified.")

if __name__ == "__main__":
    verify_manifest()
