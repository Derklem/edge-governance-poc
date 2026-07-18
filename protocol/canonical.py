from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .errors import ErrorCode, ProtocolError


from types import MappingProxyType

HASH_DOMAINS = MappingProxyType({
    "STATE": b"EDGE_GOVERNANCE:STATE:V1\x00",
    "EVENT": b"EDGE_GOVERNANCE:EVENT:V1\x00",
    "PROPOSAL": b"EDGE_GOVERNANCE:PROPOSAL:V1\x00",
    "TRANSACTION": b"EDGE_GOVERNANCE:TRANSACTION:V1\x00",
    "CHECKPOINT": b"EDGE_GOVERNANCE:CHECKPOINT:V1\x00",
    "MANIFEST": b"EDGE_GOVERNANCE:MANIFEST:V1\x00",
})


def validate_canonical_domain(value: Any, path: str = "$") -> None:
    if value is None or isinstance(value, str):
        return

    if isinstance(value, bool):
        return

    if isinstance(value, int):
        if not -(2**63) <= value <= (2**63 - 1):
            raise ProtocolError(
                ErrorCode.CANONICAL_INTEGER_OUT_OF_RANGE,
                f"{path}: integer outside signed 64-bit range",
                path=path,
            )
        return

    if isinstance(value, float):
        raise ProtocolError(
            ErrorCode.CANONICAL_FLOAT_FORBIDDEN,
            f"{path}: floating-point values are not allowed in Protocol V1",
            path=path,
        )

    if isinstance(value, list):
        for index, item in enumerate(value):
            validate_canonical_domain(item, f"{path}[{index}]")
        return

    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ProtocolError(
                    ErrorCode.CANONICAL_OBJECT_KEY_NOT_STRING,
                    f"{path}: object key {key!r} is not a string",
                    path=path,
                )
            validate_canonical_domain(item, f"{path}.{key}")
        return

    raise ProtocolError(
        ErrorCode.CANONICAL_UNSUPPORTED_TYPE,
        f"{path}: unsupported type {type(value).__name__}",
        path=path,
    )


def canonical_json_bytes(value: Any) -> bytes:
    """Return the deterministic UTF-8 JSON representation of a supported value."""
    validate_canonical_domain(value)
    try:
        text = json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ProtocolError(
            ErrorCode.CANONICAL_UNSUPPORTED_TYPE,
            str(exc)
        ) from exc

    return text.encode("utf-8")


def compute_domain_hash(domain: str, value: Any) -> str:
    """Return the lowercase SHA-256 digest of canonical JSON bytes prefixed by domain."""
    try:
        prefix = HASH_DOMAINS[domain]
    except KeyError as exc:
        raise ProtocolError(
            ErrorCode.HASH_DOMAIN_UNKNOWN,
            f"Unsupported hash domain: {domain}",
        ) from exc

    payload = prefix + canonical_json_bytes(value)
    return hashlib.sha256(payload).hexdigest()


def compute_bytes_hash(data: bytes) -> str:
    """Return the lowercase SHA-256 digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def write_canonical_json(path: Path, value: Any) -> None:
    """Write a value to a file as canonical JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_json_bytes(value))


EVENT_HASH_EXCLUDED_FIELDS = {"event_hash"}


def event_hash_payload(event: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of the event without the fields excluded from hashing."""
    return {
        key: value
        for key, value in event.items()
        if key not in EVENT_HASH_EXCLUDED_FIELDS
    }


def compute_event_hash(event: dict[str, Any]) -> str:
    """Compute the domain hash of an event, excluding its own event_hash field."""
    return compute_domain_hash("EVENT", event_hash_payload(event))

PROPOSAL_HASH_EXCLUDED_FIELDS = {"proposal_hash"}

def proposal_hash_payload(proposal: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of the proposal without the fields excluded from hashing."""
    return {
        key: value
        for key, value in proposal.items()
        if key not in PROPOSAL_HASH_EXCLUDED_FIELDS
    }

def compute_proposal_hash(proposal: dict[str, Any]) -> str:
    """Compute the domain hash of a proposal, excluding its own proposal_hash field."""
    return compute_domain_hash("PROPOSAL", proposal_hash_payload(proposal))

def compute_state_hash(state: dict[str, Any]) -> str:
    """Compute the domain hash of a state projection."""
    return compute_domain_hash("STATE", state)
