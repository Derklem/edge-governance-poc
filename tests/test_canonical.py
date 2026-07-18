import math
import tempfile
from pathlib import Path

import pytest
from protocol.canonical import (
    canonical_json_bytes,
    compute_domain_hash,
    compute_bytes_hash,
    write_canonical_json,
    compute_event_hash,
    compute_state_hash,
)
from protocol.errors import ProtocolError, ErrorCode

def test_dict_order_invariance():
    dict1 = {"a": 1, "b": 2, "c": 3}
    dict2 = {"c": 3, "a": 1, "b": 2}
    assert canonical_json_bytes(dict1) == canonical_json_bytes(dict2)
    assert compute_domain_hash("STATE", dict1) == compute_domain_hash("STATE", dict2)

def test_unicode_preservation():
    val = {"test": "日本語"}
    b = canonical_json_bytes(val)
    assert b == b'{"test":"\xe6\x97\xa5\xe6\x9c\xac\xe8\xaa\x9e"}'

def test_nan_and_inf_rejected():
    with pytest.raises(ProtocolError) as exc:
        canonical_json_bytes({"val": math.nan})
    assert exc.value.code == ErrorCode.CANONICAL_FLOAT_FORBIDDEN

    with pytest.raises(ProtocolError) as exc:
        canonical_json_bytes({"val": math.inf})
    assert exc.value.code == ErrorCode.CANONICAL_FLOAT_FORBIDDEN

    with pytest.raises(ProtocolError) as exc:
        canonical_json_bytes({"val": -math.inf})
    assert exc.value.code == ErrorCode.CANONICAL_FLOAT_FORBIDDEN

def test_unsupported_type_rejected():
    with pytest.raises(ProtocolError) as exc:
        canonical_json_bytes({"val": set([1, 2, 3])})
    assert exc.value.code == ErrorCode.CANONICAL_UNSUPPORTED_TYPE

def test_non_string_keys_rejected():
    with pytest.raises(ProtocolError) as exc:
        canonical_json_bytes({1: "value"})
    assert exc.value.code == ErrorCode.CANONICAL_OBJECT_KEY_NOT_STRING

    with pytest.raises(ProtocolError) as exc:
        canonical_json_bytes({True: "value"})
    assert exc.value.code == ErrorCode.CANONICAL_OBJECT_KEY_NOT_STRING

def test_float_values_rejected():
    with pytest.raises(ProtocolError) as exc:
        canonical_json_bytes({"nested": [{"x": 1.2}]})
    assert exc.value.code == ErrorCode.CANONICAL_FLOAT_FORBIDDEN

def test_integer_bounds_enforced():
    valid_int = 2**63 - 1
    invalid_int = 2**63
    
    # Should pass
    canonical_json_bytes({"val": valid_int})
    
    # Should fail
    with pytest.raises(ProtocolError) as exc:
        canonical_json_bytes({"val": invalid_int})
    assert exc.value.code == ErrorCode.CANONICAL_INTEGER_OUT_OF_RANGE
    
    invalid_negative = -(2**63) - 1
    with pytest.raises(ProtocolError) as exc:
        canonical_json_bytes({"val": invalid_negative})
    assert exc.value.code == ErrorCode.CANONICAL_INTEGER_OUT_OF_RANGE

def test_boolean_is_not_rejected_as_int():
    # Python bools subclass int. Make sure they are allowed.
    canonical_json_bytes({"val": True, "val2": False})

def test_domain_separation():
    val = {"foo": "bar"}
    state_hash = compute_domain_hash("STATE", val)
    event_hash = compute_domain_hash("EVENT", val)
    assert state_hash != event_hash

def test_unknown_domain_rejected():
    with pytest.raises(ProtocolError) as exc:
        compute_domain_hash("FAKE_DOMAIN", {"foo": "bar"})
    assert exc.value.code == ErrorCode.HASH_DOMAIN_UNKNOWN

def test_event_hash_excluded_once():
    event = {
        "event_id": "EVT_001",
        "payload": "data",
        "event_hash": "dummy_hash"
    }
    expected_event = {
        "event_id": "EVT_001",
        "payload": "data"
    }
    assert compute_event_hash(event) == compute_domain_hash("EVENT", expected_event)

def test_state_hash():
    state = {"records": {}}
    assert compute_state_hash(state) == compute_domain_hash("STATE", state)
