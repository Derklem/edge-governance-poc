from typing import Any, Callable
from pathlib import Path
import jsonschema

from .operations import add_record
from .parser import parse_secure_json
from .errors import ErrorCode, ProtocolError

OperationFunction = Callable[[dict[str, Any], dict[str, Any], dict[str, Any]], dict[str, Any]]

REGISTERED_OPERATIONS: dict[tuple[str, int], OperationFunction] = {
    ("ADD_RECORD", 1): add_record,
}

def verify_registry():
    BASE = Path(__file__).parent
    registry_path = BASE.parent / "operation_registry.v1.json"
    if not registry_path.exists():
        raise ProtocolError(ErrorCode.OPERATION_REGISTRY_INVALID, "Missing operation registry JSON")
        
    registry_schema_path = BASE / "schemas/operation_registry.v1.schema.json"
    if not registry_schema_path.exists():
        raise ProtocolError(ErrorCode.OPERATION_SCHEMA_NOT_FOUND, "Missing operation registry schema")
        
    registry_json = parse_secure_json(registry_path.read_bytes())
    registry_schema = parse_secure_json(registry_schema_path.read_bytes())
    
    try:
        jsonschema.validate(instance=registry_json, schema=registry_schema)
    except jsonschema.ValidationError as exc:
        raise ProtocolError(ErrorCode.OPERATION_REGISTRY_INVALID, f"Registry JSON invalid: {exc}")
        
    normative_ops = set()
    for op in registry_json["operations"]:
        op_key = (op["operation"], op["operation_version"])
        normative_ops.add(op_key)
        
        payload_schema = BASE / op["payload_schema"]
        if not payload_schema.exists():
            raise ProtocolError(ErrorCode.OPERATION_SCHEMA_NOT_FOUND, f"Missing payload schema: {payload_schema}")
            
        context_schema = BASE / op["context_schema"]
        if not context_schema.exists():
            raise ProtocolError(ErrorCode.OPERATION_SCHEMA_NOT_FOUND, f"Missing context schema: {context_schema}")
            
        if op_key not in REGISTERED_OPERATIONS:
            raise ProtocolError(
                ErrorCode.OPERATION_REGISTRY_IMPLEMENTATION_MISMATCH,
                f"Normative operation {op_key} is missing from Python implementation"
            )
            
    for py_op_key in REGISTERED_OPERATIONS:
        if py_op_key not in normative_ops:
            raise ProtocolError(
                ErrorCode.OPERATION_REGISTRY_IMPLEMENTATION_MISMATCH,
                f"Python operation {py_op_key} is not in normative registry"
            )

verify_registry()
