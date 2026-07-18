import copy
from typing import Any

from ..errors import ErrorCode, ProtocolError

def add_record(state: dict[str, Any], payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    """
    Pure transition function for ADD_RECORD.
    
    payload: {
        "record_id": "REC_...",
        "content": {...}
    }
    
    context: {
        "event_id": "EVT_..."
    }
    """
    record_id = payload["record_id"]
    content = payload["content"]

    # Do not mutate the old state
    new_state = copy.deepcopy(state)
    
    # Initialize records if missing (genesis handles this, but just in case)
    if "records" not in new_state:
        raise ProtocolError(
            ErrorCode.POLICY_VIOLATION,
            "State is malformed: 'records' missing"
        )
        
    if record_id in new_state["records"]:
        raise ProtocolError(
            ErrorCode.POLICY_VIOLATION,
            f"Record {record_id} already exists"
        )
        
    new_state["records"][record_id] = {
        "record_id": record_id,
        "content": copy.deepcopy(content),
        "created_by_event": context["event_id"]
    }
    
    return new_state
