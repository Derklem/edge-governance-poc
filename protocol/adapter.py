from typing import Any
from .parser import parse_secure_json
from .canonical import validate_canonical_domain

MAX_PROPOSAL_BYTES = 100_000

class IntakeError(Exception):
    """Raised for malformed untrusted input."""
    pass

def receive_untrusted_proposal(raw_bytes: bytes) -> dict[str, Any]:
    """
    Accept untrusted bytes and return a parsed, sanitized dictionary.
    Rejects malformed transport/input without attempting repair.
    """
    if len(raw_bytes) > MAX_PROPOSAL_BYTES:
        raise IntakeError(f"Proposal exceeds maximum allowed size of {MAX_PROPOSAL_BYTES} bytes")
        
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        raise IntakeError("UTF-8 BOM is prohibited")
        
    try:
        # parse_secure_json strictly decodes UTF-8 and limits nesting depth
        parsed = parse_secure_json(raw_bytes)
    except Exception as exc:
        raise IntakeError(f"Malformed JSON payload: {exc}") from exc
        
    if not isinstance(parsed, dict):
        raise IntakeError("Proposal root must be a JSON object")
        
    try:
        # Enforce no floats and signed 64-bit integer bounds
        validate_canonical_domain(parsed)
    except Exception as exc:
        raise IntakeError(f"Payload contains non-canonical types (e.g. floats, overflowed ints): {exc}") from exc
        
    return parsed
