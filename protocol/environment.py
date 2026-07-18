from dataclasses import dataclass
from typing import Mapping, Any, Callable

@dataclass(frozen=True)
class VerifiedOperation:
    name: str
    version: int
    payload_schema: Mapping[str, Any]
    implementation: Callable

@dataclass(frozen=True)
class VerifiedProtocolEnvironment:
    expected_manifest_hash: str
    protocol_id: str
    protocol_version: int
    supported_policy_version: int
    
    proposal_schema: dict[str, Any]
    intake_schema: dict[str, Any]
    
    operations: dict[tuple[str, int], VerifiedOperation]

def load_protocol_environment() -> VerifiedProtocolEnvironment:
    """Helper to bootstrap the read-only trusted environment context."""
    import json
    from pathlib import Path
    from .parser import parse_secure_json, compute_domain_hash
    from .operations import add_record
    
    BASE = Path(__file__).parent
    SCHEMA_DIR = BASE / "schemas"
    
    manifest_bytes = (BASE.parent / "protocol_manifest.v1.json").read_bytes()
    manifest_hash = compute_domain_hash("MANIFEST", parse_secure_json(manifest_bytes))
    
    return VerifiedProtocolEnvironment(
        expected_manifest_hash=manifest_hash,
        protocol_id="EDGE_GOVERNANCE",
        protocol_version=1,
        supported_policy_version=1,
        proposal_schema=json.loads((SCHEMA_DIR / "proposal.schema.json").read_bytes()),
        intake_schema=json.loads((SCHEMA_DIR / "boundary/intake_proposal.v1.schema.json").read_bytes()),
        operations={
            ("ADD_RECORD", 1): VerifiedOperation(
                name="ADD_RECORD",
                version=1,
                payload_schema=json.loads((SCHEMA_DIR / "operations/add_record.v1.schema.json").read_bytes()),
                implementation=add_record
            )
        }
    )
