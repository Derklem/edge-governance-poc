import json
import tempfile
from pathlib import Path

import pytest
from protocol.parser import ingest_artifact, parse_secure_json
from protocol.canonical import canonical_json_bytes, compute_domain_hash
from protocol.errors import ProtocolError

def test_protocol_vectors():
    vector_path = Path("protocol_vectors/v1.json")
    if not vector_path.exists():
        pytest.skip("Vectors file not found")
        
    data = json.loads(vector_path.read_text("utf-8"))
    for vector in data["vectors"]:
        encoding = vector["input_encoding"]
        expected = vector["expected"]
        
        if expected["status"] == "ACCEPTED":
            assert encoding == "json"
            val = vector["input"]
            c_bytes = canonical_json_bytes(val)
            assert c_bytes.hex() == expected["canonical_utf8_hex"]
            
            for domain, expected_hash in expected.get("domain_hashes", {}).items():
                assert compute_domain_hash(domain, val) == expected_hash
                
        elif expected["status"] == "REJECTED":
            error_code = expected["error_code"]
            
            if encoding == "utf8_hex":
                raw_bytes = bytes.fromhex(vector["input_hex"])
                with pytest.raises(ProtocolError) as exc:
                    # parse_secure_json doesn't do canonical checks, ingest_artifact does.
                    with tempfile.TemporaryDirectory() as tmpdir:
                        path = Path(tmpdir) / "art.json"
                        path.write_bytes(raw_bytes)
                        ingest_artifact(path, "PROPOSAL")
                assert exc.value.code == error_code
                
            elif encoding == "raw_hex":
                raw_bytes = bytes.fromhex(vector["input_hex"])
                with pytest.raises(ProtocolError) as exc:
                    with tempfile.TemporaryDirectory() as tmpdir:
                        path = Path(tmpdir) / "art.json"
                        path.write_bytes(raw_bytes)
                        ingest_artifact(path, "PROPOSAL")
                assert exc.value.code == error_code
                
            elif encoding == "json":
                val = vector["input"]
                with pytest.raises(ProtocolError) as exc:
                    canonical_json_bytes(val)
                assert exc.value.code == error_code
                
            elif encoding == "reference_constructor":
                ctor = vector["constructor"]
                if ctor == "DICT_WITH_INTEGER_KEY":
                    val = {1: "a"}
                elif ctor == "INT_OVER_64_BIT":
                    val = {"val": 2**63}
                else:
                    raise ValueError(f"Unknown constructor: {ctor}")
                    
                with pytest.raises(ProtocolError) as exc:
                    canonical_json_bytes(val)
                assert exc.value.code == error_code
