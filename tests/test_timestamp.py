import pytest
from protocol.timestamp import generate_timestamp, validate_timestamp
from protocol.errors import ProtocolError, ErrorCode

def test_generate_timestamp_format():
    ts = generate_timestamp()
    validate_timestamp(ts)

def test_validate_timestamp_valid():
    validate_timestamp("2026-07-16T23:14:08.123456Z")
    validate_timestamp("2000-01-01T00:00:00.000000Z")

def test_validate_timestamp_invalid_type():
    with pytest.raises(ProtocolError) as exc:
        validate_timestamp(123456789)
    assert exc.value.code == ErrorCode.TIMESTAMP_INVALID

def test_validate_timestamp_invalid_format():
    invalid_formats = [
        "2026-07-16T23:14:08Z", # missing microseconds
        "2026-07-16 23:14:08.123456Z", # space instead of T
        "2026/07/16T23:14:08.123456Z", # slashes
        "2026-07-16T23:14:08.123456+00:00", # missing Z
        "2026-07-16T23:14:08.12345Z", # 5 decimal places
    ]
    for ts in invalid_formats:
        with pytest.raises(ProtocolError) as exc:
            validate_timestamp(ts)
        assert exc.value.code == ErrorCode.TIMESTAMP_INVALID

def test_validate_timestamp_impossible_date():
    # February 29th on a non-leap year
    with pytest.raises(ProtocolError) as exc:
        validate_timestamp("2026-02-29T00:00:00.000000Z")
    assert exc.value.code == ErrorCode.TIMESTAMP_INVALID

    # Invalid month
    with pytest.raises(ProtocolError) as exc:
        validate_timestamp("2026-13-01T00:00:00.000000Z")
    assert exc.value.code == ErrorCode.TIMESTAMP_INVALID
