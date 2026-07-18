from datetime import datetime, timezone
import re

from .errors import ErrorCode, ProtocolError

UTC_TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"
UTC_TIMESTAMP_REGEX = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z$")


def generate_timestamp() -> str:
    """Generate the current time as a strict Protocol V1 timestamp string."""
    now = datetime.now(timezone.utc)
    return now.strftime(UTC_TIMESTAMP_FORMAT)



def generate_iso_timestamp() -> str:
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"

def validate_protocol_timestamp(ts: str) -> None:
    # Must end in Z, length must be exactly 27: YYYY-MM-DDTHH:MM:SS.ffffffZ
    if len(ts) != 27 or not ts.endswith("Z") or ts[10] != "T" or ts[19] != ".":
        raise ProtocolError(ErrorCode.TIMESTAMP_INVALID, f"Timestamp violates strict format: {ts}")
        
    try:
        # Validate calendar validity
        datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S.%fZ")
    except ValueError as e:
        raise ProtocolError(ErrorCode.TIMESTAMP_INVALID, f"Timestamp fails calendar parsing: {ts}")

def validate_timestamp(timestamp_str: str) -> None:
    """
    Validate that a string perfectly matches the Protocol V1 UTC microsecond format
    and represents a valid date.
    """
    if not isinstance(timestamp_str, str):
        raise ProtocolError(
            ErrorCode.TIMESTAMP_INVALID,
            f"Timestamp must be a string, got {type(timestamp_str).__name__}"
        )

    if not UTC_TIMESTAMP_REGEX.match(timestamp_str):
        raise ProtocolError(
            ErrorCode.TIMESTAMP_INVALID,
            f"Timestamp {timestamp_str!r} does not match exact format YYYY-MM-DDTHH:MM:SS.ffffffZ"
        )
    
    try:
        # Round-trip it to ensure impossible dates (like Feb 29 on non-leap years) are rejected.
        parsed = datetime.strptime(timestamp_str, UTC_TIMESTAMP_FORMAT)
        parsed = parsed.replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise ProtocolError(
            ErrorCode.TIMESTAMP_INVALID,
            f"Timestamp {timestamp_str!r} is not a valid calendar date: {exc}"
        ) from exc
