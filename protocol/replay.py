import json
from pathlib import Path
from typing import Any, Iterable

import jsonschema

from .canonical import compute_event_hash, compute_state_hash, canonical_json_bytes, validate_canonical_domain
from .errors import ErrorCode, ProtocolError
from .parser import parse_secure_json
from .registry import REGISTERED_OPERATIONS
from .timestamp import validate_protocol_timestamp

def _load_schema(schema_path: str) -> dict:
    path = Path(__file__).parent / schema_path
    return parse_secure_json(path.read_bytes())

_EVENT_SCHEMA = _load_schema("schemas/event.schema.json")
_STATE_SCHEMA = _load_schema("schemas/state.schema.json")
_TRANSITION_CONTEXT_SCHEMA = _load_schema("schemas/transition_context.v1.schema.json")

def _validate_state(state: dict[str, Any]) -> None:
    try:
        jsonschema.validate(instance=state, schema=_STATE_SCHEMA)
    except jsonschema.ValidationError as exc:
        raise ProtocolError(ErrorCode.STATE_SCHEMA_INVALID, f"State failed schema validation: {exc}")
        
    # Semantic Invariants
    for key, record in state.get("records", {}).items():
        if key != record.get("record_id"):
            raise ProtocolError(
                ErrorCode.STATE_RECORD_ID_MISMATCH,
                f"Record map key {key} does not match embedded record_id {record.get('record_id')}"
            )

def replay_ledger(events: Iterable[dict[str, Any]], *, expected_manifest_hash: str) -> dict[str, Any]:
    """
    Replay a sequence of canonical events to reconstruct the state.
    Enforces strict protocol constraints and exact validation orderings.
    """
    state: dict[str, Any] | None = None
    last_event_hash: str | None = None
    expected_sequence = 0
    ledger_id: str | None = None
    
    for event in events:
        # 1. Canonical-domain validation
        validate_canonical_domain(event)
        
        # 2. Event-schema validation
        try:
            jsonschema.validate(instance=event, schema=_EVENT_SCHEMA)
        except jsonschema.ValidationError as exc:
            raise ProtocolError(ErrorCode.EVENT_SCHEMA_INVALID, f"Event failed schema validation: {exc}")
            
        # 3. Timestamp validation
        validate_protocol_timestamp(event["committed_at"])
        
        event_type = event["event_type"]
        sequence = event["sequence"]
        current_ledger_id = event["ledger_id"]
        
        if sequence == 0:
            # Genesis Path
            # 4. Protocol and version validation
            if event["protocol"] != "EDGE_GOVERNANCE":
                raise ProtocolError(ErrorCode.PROTOCOL_ID_UNSUPPORTED, f"Unsupported protocol: {event['protocol']}")
            if event["protocol_version"] != 1:
                raise ProtocolError(ErrorCode.PROTOCOL_VERSION_UNSUPPORTED, f"Unsupported protocol version: {event['protocol_version']}")
            if event["state_schema_version"] != 1:
                raise ProtocolError(ErrorCode.STATE_SCHEMA_VERSION_UNSUPPORTED, f"Unsupported state schema version: {event['state_schema_version']}")
            if event["operation_registry_version"] != 1:
                raise ProtocolError(ErrorCode.OPERATION_REGISTRY_VERSION_UNSUPPORTED, f"Unsupported registry version: {event['operation_registry_version']}")
                
            # 5. Trusted-manifest-hash validation
            if event["protocol_manifest_hash"] != expected_manifest_hash:
                raise ProtocolError(ErrorCode.PROTOCOL_MANIFEST_HASH_MISMATCH, "Genesis is not bound to the trusted protocol manifest")
                
            # 6. Initial-state schema validation
            # 7. Initial-state semantic invariants
            _validate_state(event["initial_state"])
            
            # 8. Event-hash validation
            computed_event_hash = compute_event_hash(event)
            if event["event_hash"] != computed_event_hash:
                raise ProtocolError(ErrorCode.EVENT_HASH_MISMATCH, "Genesis event hash mismatch")
                
            # 9. Result-state-hash validation
            state = event["initial_state"]
            computed_state_hash = compute_state_hash(state)
            if event["result_state_hash"] != computed_state_hash:
                raise ProtocolError(ErrorCode.RESULT_STATE_HASH_MISMATCH, "Genesis result_state_hash mismatch")
                
            ledger_id = current_ledger_id
            
        else:
            if event_type == "PROPOSAL_ACCEPTED":
                # Accepted Event Path
                # 4. Current-state schema and semantic validation
                _validate_state(state)
                
                # 5. Sequence and ledger-identity validation
                if sequence != expected_sequence:
                    raise ProtocolError(ErrorCode.LEDGER_SEQUENCE_DISCONTINUITY, f"Chain discontinuity: expected {expected_sequence}, got {sequence}")
                if current_ledger_id != ledger_id:
                    raise ProtocolError(ErrorCode.LEDGER_ID_MISMATCH, f"Ledger ID mismatch: expected {ledger_id}, got {current_ledger_id}")
                    
                # 6. Previous-event-hash validation
                if event["previous_event_hash"] != last_event_hash:
                    raise ProtocolError(ErrorCode.PREVIOUS_EVENT_HASH_MISMATCH, "Previous event hash mismatch")
                    
                # 7. Event-hash validation
                computed_event_hash = compute_event_hash(event)
                if event["event_hash"] != computed_event_hash:
                    raise ProtocolError(ErrorCode.EVENT_HASH_MISMATCH, "Event hash mismatch")
                    
                # 8. Parent-state-hash validation
                current_state_hash = compute_state_hash(state)
                if event["parent_state_hash"] != current_state_hash:
                    raise ProtocolError(ErrorCode.PARENT_STATE_HASH_MISMATCH, "Parent state hash mismatch")
                    
                # 9. Operation-registry resolution
                op_name = event["operation"]
                op_ver = event["operation_version"]
                operation_func = REGISTERED_OPERATIONS.get((op_name, op_ver))
                if not operation_func:
                    raise ProtocolError(ErrorCode.OPERATION_UNSUPPORTED, f"Unsupported operation: {op_name} v{op_ver}")
                    
                registry_path = Path(__file__).parent.parent / "operation_registry.v1.json"
                registry_json = parse_secure_json(registry_path.read_bytes())
                payload_schema_path = None
                for op in registry_json["operations"]:
                    if op["operation"] == op_name and op["operation_version"] == op_ver:
                        payload_schema_path = op["payload_schema"]
                        break
                        
                if not payload_schema_path:
                    raise ProtocolError(ErrorCode.OPERATION_SCHEMA_NOT_FOUND, f"Schema not found for operation {op_name} v{op_ver}")
                    
                payload_schema = _load_schema(payload_schema_path)
                
                # 10. Payload-schema validation
                try:
                    jsonschema.validate(instance=event["normalized_payload"], schema=payload_schema)
                except jsonschema.ValidationError as exc:
                    raise ProtocolError(ErrorCode.OPERATION_PAYLOAD_SCHEMA_INVALID, f"Payload schema validation failed: {exc}")
                    
                # 11. Transition-context-schema validation
                context = {"event_id": event["event_id"]}
                try:
                    jsonschema.validate(instance=context, schema=_TRANSITION_CONTEXT_SCHEMA)
                except jsonschema.ValidationError as exc:
                    raise ProtocolError(ErrorCode.TRANSITION_CONTEXT_SCHEMA_INVALID, f"Context schema validation failed: {exc}")
                    
                # 12. Pure transition execution
                state = operation_func(state, event["normalized_payload"], context)
                
                # 13. Result-state schema and semantic validation
                _validate_state(state)
                
                # 14. Result-state-hash validation
                computed_state_hash = compute_state_hash(state)
                if event["result_state_hash"] != computed_state_hash:
                    raise ProtocolError(ErrorCode.RESULT_STATE_HASH_MISMATCH, "Result state hash mismatch")
                    
            elif event_type == "PROPOSAL_REJECTED":
                # Rejected Event Path
                # 4. Current-state schema and semantic validation
                _validate_state(state)
                
                # 5. Sequence and ledger-identity validation
                if sequence != expected_sequence:
                    raise ProtocolError(ErrorCode.LEDGER_SEQUENCE_DISCONTINUITY, f"Chain discontinuity: expected {expected_sequence}, got {sequence}")
                if current_ledger_id != ledger_id:
                    raise ProtocolError(ErrorCode.LEDGER_ID_MISMATCH, f"Ledger ID mismatch: expected {ledger_id}, got {current_ledger_id}")
                    
                # 6. Previous-event-hash validation
                if event["previous_event_hash"] != last_event_hash:
                    raise ProtocolError(ErrorCode.PREVIOUS_EVENT_HASH_MISMATCH, "Previous event hash mismatch")
                    
                # 7. Event-hash validation
                computed_event_hash = compute_event_hash(event)
                if event["event_hash"] != computed_event_hash:
                    raise ProtocolError(ErrorCode.EVENT_HASH_MISMATCH, "Event hash mismatch")
                    
                # 8. Parent-state-hash validation
                current_state_hash = compute_state_hash(state)
                if event["parent_state_hash"] != current_state_hash:
                    raise ProtocolError(ErrorCode.PARENT_STATE_HASH_MISMATCH, "Parent state hash mismatch")
                    
                # 9. Require result_state_hash == parent_state_hash
                if event["result_state_hash"] != event["parent_state_hash"]:
                    raise ProtocolError(ErrorCode.RESULT_STATE_HASH_MISMATCH, "Rejected event must not mutate state")
                    
                # 10. Preserve current state without operation resolution or execution
                pass
            
            else:
                raise ProtocolError(ErrorCode.EVENT_TYPE_UNSUPPORTED, f"Unknown event type: {event_type}")

        # Advance sequence
        last_event_hash = computed_event_hash
        expected_sequence += 1
        
    if state is None:
        raise ProtocolError(ErrorCode.LEDGER_EMPTY, "Ledger is empty")
        
    return state


def load_ledger_file(path: Path) -> list[dict[str, Any]]:
    """Load a ledger from a jsonl file, enforcing strict byte constraints."""
    raw = path.read_bytes()
    if not raw:
        return []
        
    if raw.startswith(b"\xef\xbb\xbf"):
        raise ProtocolError(ErrorCode.JSON_UTF8_BOM_FORBIDDEN, "Ledger contains forbidden UTF-8 BOM")
        
    if not raw.endswith(b"\n"):
        raise ProtocolError(ErrorCode.LEDGER_PARTIAL_FINAL_LINE, "Ledger lacks trailing newline")
        
    lines = raw[:-1].split(b"\n")
    if any(line == b"" for line in lines):
        raise ProtocolError(ErrorCode.LEDGER_BLANK_LINE, "Ledger contains blank lines")
        
    events = []
    for i, line in enumerate(lines, 1):
        event = parse_secure_json(line)
        
        # Explicitly validate canonical domain BEFORE canonical_json_bytes comparison
        validate_canonical_domain(event)
        
        if canonical_json_bytes(event) != line:
            raise ProtocolError(ErrorCode.LEDGER_EVENT_NOT_CANONICAL, f"Ledger event at line {i} is not canonically serialized")
        events.append(event)
        
    return events
