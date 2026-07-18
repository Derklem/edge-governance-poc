from dataclasses import dataclass, field
from typing import Mapping, Any
import jsonschema
import json
from pathlib import Path
from copy import deepcopy

from .parser import parse_secure_json
from .canonical import compute_proposal_hash, canonical_json_bytes
from .registry import REGISTERED_OPERATIONS
from .timestamp import validate_protocol_timestamp
from .environment import VerifiedProtocolEnvironment

class GateError(Exception):
    """Raised for structurally invalid or unsupported proposals."""
    pass

@dataclass(frozen=True)
class GateContext:
    proposal_id: str
    target_ledger_id: str
    parent_state_hash: str
    created_at: str
    generator_name: str
    generator_version: str

@dataclass(frozen=True)
class CanonicalProposal:
    canonical_bytes: bytes
    proposal_hash: str
    
    @property
    def value(self) -> dict[str, Any]:
        return parse_secure_json(self.canonical_bytes)

def canonicalize_proposal(intake: Mapping[str, Any], context: GateContext, env: VerifiedProtocolEnvironment) -> CanonicalProposal:
    # 1. Validate the external intake schema.
    try:
        jsonschema.validate(instance=intake, schema=env.intake_schema)
    except jsonschema.ValidationError as exc:
        raise GateError(f"Intake schema validation failed: {exc}") from exc
        
    operation_name = intake["operation"]
    # We enforce operation_version = 1 for now via registry lookup
    operation_version = 1
    
    # 2. Resolve the operation against the verified registry.
    op_key = (operation_name, operation_version)
    if op_key not in env.operations:
        raise GateError(f"Unsupported operation: {operation_name} v{operation_version}")
        
    verified_op = env.operations[op_key]
    payload_schema = verified_op.payload_schema
        
    # 3. Validate its payload.
    try:
        jsonschema.validate(instance=intake["payload"], schema=payload_schema)
    except jsonschema.ValidationError as exc:
        raise GateError(f"Payload schema validation failed: {exc}") from exc
        
    # Validate timestamp
    try:
        validate_protocol_timestamp(context.created_at)
    except Exception as exc:
        raise GateError(f"Context created_at is invalid: {exc}") from exc
        
    # 4. Construct the complete canonical proposal from intake plus trusted context.
    proposal = {
        "schema_version": 1,
        "proposal_id": context.proposal_id,
        "target_ledger_id": context.target_ledger_id,
        "parent_state_hash": context.parent_state_hash,
        "operation": operation_name,
        "payload": deepcopy(intake["payload"]),
        "evidence_refs": deepcopy(intake["evidence_refs"]),
        "created_at": context.created_at,
        "generator": {
            "name": context.generator_name,
            "version": context.generator_version
        }
    }
    
    # 5. Compute actual proposal_hash
    proposal_hash = compute_proposal_hash(proposal)
    proposal["proposal_hash"] = proposal_hash
    
    # 6. Validate against the frozen RC1 proposal schema.
    try:
        jsonschema.validate(instance=proposal, schema=env.proposal_schema)
    except jsonschema.ValidationError as exc:
        raise GateError(f"Canonical proposal failed RC1 schema validation: {exc}") from exc
        
    assert compute_proposal_hash(proposal) == proposal["proposal_hash"]
    
    # 7. Return an immutable canonical representation.
    return CanonicalProposal(
        canonical_bytes=canonical_json_bytes(proposal),
        proposal_hash=proposal_hash
    )
