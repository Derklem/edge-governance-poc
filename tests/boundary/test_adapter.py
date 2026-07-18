import pytest
import json

from protocol.adapter import receive_untrusted_proposal, IntakeError, MAX_PROPOSAL_BYTES

def test_valid_payload():
    payload = b'{"operation": "ADD_RECORD", "payload": {"record_id": "r1"}, "evidence_refs": []}'
    parsed = receive_untrusted_proposal(payload)
    assert parsed["operation"] == "ADD_RECORD"

def test_over_max_length():
    payload = b'{"a": "' + b'x' * MAX_PROPOSAL_BYTES + b'"}'
    with pytest.raises(IntakeError) as exc:
        receive_untrusted_proposal(payload)
    assert "exceeds maximum allowed size" in str(exc.value)

def test_invalid_json():
    with pytest.raises(IntakeError):
        receive_untrusted_proposal(b'{"a": 1')

def test_utf8_bom():
    with pytest.raises(IntakeError) as exc:
        receive_untrusted_proposal(b'\xef\xbb\xbf{"a": 1}')
    assert "UTF-8 BOM is prohibited" in str(exc.value)

def test_not_an_object():
    with pytest.raises(IntakeError) as exc:
        receive_untrusted_proposal(b'[1, 2, 3]')
    assert "Proposal root must be a JSON object" in str(exc.value)

def test_has_floats():
    with pytest.raises(IntakeError) as exc:
        receive_untrusted_proposal(b'{"a": 1.5}')
    assert "non-canonical types" in str(exc.value)

def test_integer_out_of_bounds():
    with pytest.raises(IntakeError) as exc:
        receive_untrusted_proposal(b'{"a": 9223372036854775808}') # 2**63
    assert "non-canonical types" in str(exc.value)

def test_duplicate_keys():
    with pytest.raises(IntakeError) as exc:
        receive_untrusted_proposal(b'{"a": 1, "a": 2}')
    assert "Malformed JSON" in str(exc.value)
