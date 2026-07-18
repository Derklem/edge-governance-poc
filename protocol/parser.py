import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .canonical import compute_bytes_hash, compute_domain_hash, validate_canonical_domain
from .errors import ErrorCode, ProtocolError

# A reasonable hard limit for an ingestion artifact in V1 (1 MB).
MAX_ARTIFACT_BYTES = 1024 * 1024


from .timestamp import generate_timestamp

@dataclass(frozen=True)
class CapturedArtifact:
    source_path: str
    raw_bytes: bytes
    size_bytes: int
    file_hash: str
    parsed_value: Any
    content_hash: str
    capture_timestamp: str
    parser_version: int


def strict_object_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Object pairs hook to reject duplicate JSON keys during parsing."""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ProtocolError(
                ErrorCode.JSON_DUPLICATE_KEY,
                f"Duplicate JSON key detected: {key}"
            )
        result[key] = value
    return result


def parse_secure_json(text: str | bytes) -> Any:
    """Parse JSON while explicitly rejecting duplicate keys."""
    try:
        if isinstance(text, bytes):
            text_str = text.decode("utf-8")
        else:
            text_str = text
            
        return json.loads(text_str, object_pairs_hook=strict_object_pairs)
    except UnicodeDecodeError as exc:
        raise ProtocolError(
            ErrorCode.JSON_INVALID_UTF8,
            "Input contains invalid UTF-8 bytes"
        ) from exc
    except json.JSONDecodeError as exc:
        raise ProtocolError(
            ErrorCode.JSON_INVALID_SYNTAX,
            f"Invalid JSON syntax: {exc}"
        ) from exc


def ingest_artifact(path: Path, expected_domain: str) -> CapturedArtifact:
    """
    Securely ingest a physical file into a CapturedArtifact.
    1. Reject symlinks.
    2. Check raw file size before loading.
    3. Read the bytes once.
    4. Hash the exact bytes.
    5. Decode strict UTF-8 without BOM.
    6. Parse JSON with duplicate-key rejection.
    7. Validate the canonical domain.
    8. Compute the normalized semantic domain hash.
    9. Return an immutable capture result.
    """
    if path.is_symlink():
        raise ProtocolError(
            ErrorCode.ARTIFACT_SYMLINK_PROHIBITED,
            f"Artifact {path} is a symlink, which is prohibited."
        )
    
    if not path.is_file():
        raise ProtocolError(
            ErrorCode.ARTIFACT_NOT_REGULAR_FILE,
            f"Artifact {path} is not a regular file."
        )

    size = path.stat().st_size
    if size > MAX_ARTIFACT_BYTES:
        raise ProtocolError(
            ErrorCode.ARTIFACT_TOO_LARGE,
            f"Artifact {path} exceeds maximum size of {MAX_ARTIFACT_BYTES} bytes."
        )

    # Read exactly once
    raw_bytes = path.read_bytes()
    actual_size = len(raw_bytes)
    
    if actual_size != size:
        raise ProtocolError(
            ErrorCode.ARTIFACT_CHANGED_DURING_CAPTURE,
            "Artifact size changed during capture"
        )
        
    if actual_size > MAX_ARTIFACT_BYTES:
        raise ProtocolError(
            ErrorCode.ARTIFACT_TOO_LARGE,
            f"Artifact {path} exceeds maximum size of {MAX_ARTIFACT_BYTES} bytes."
        )
        
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        raise ProtocolError(
            ErrorCode.JSON_UTF8_BOM_FORBIDDEN,
            "Input contains forbidden UTF-8 BOM"
        )
        
    file_hash = compute_bytes_hash(raw_bytes)

    # Strict parse
    parsed_value = parse_secure_json(raw_bytes)
    
    # Validate Canonical Domain recursively (catches floats, non-string keys, out-of-bounds ints)
    validate_canonical_domain(parsed_value)
    
    # Compute the domain-separated normalized semantic hash
    content_hash = compute_domain_hash(expected_domain, parsed_value)
    
    if expected_domain == "PROPOSAL":
        from .canonical import compute_proposal_hash
        expected_proposal_hash = compute_proposal_hash(parsed_value)
        if parsed_value.get("proposal_hash") != expected_proposal_hash:
            raise ProtocolError(
                ErrorCode.PROPOSAL_HASH_MISMATCH,
                "Proposal hash does not match canonical proposal content"
            )

    return CapturedArtifact(
        source_path=str(path.resolve()),
        raw_bytes=raw_bytes,
        size_bytes=size,
        file_hash=file_hash,
        parsed_value=parsed_value,
        content_hash=content_hash,
        capture_timestamp=generate_timestamp(),
        parser_version=1,
    )
