import pytest
from pathlib import Path

from protocol.parser import parse_secure_json, compute_domain_hash
from protocol.environment import VerifiedProtocolEnvironment, VerifiedOperation
from protocol.operations import add_record

@pytest.fixture
def manifest_hash():
    manifest = parse_secure_json(Path("protocol_manifest.v1.json").read_bytes())
    return compute_domain_hash("MANIFEST", manifest)

@pytest.fixture
def trust_env(manifest_hash):
    proposal_schema = parse_secure_json(Path("protocol/schemas/proposal.schema.json").read_bytes())
    intake_schema = parse_secure_json(Path("protocol/schemas/boundary/intake_proposal.v1.schema.json").read_bytes())
    add_record_schema = parse_secure_json(Path("protocol/schemas/operations/add_record.v1.schema.json").read_bytes())
    
    return VerifiedProtocolEnvironment(
        expected_manifest_hash=manifest_hash,
        protocol_id="EDGE_GOVERNANCE",
        protocol_version=1,
        supported_policy_version=1,
        proposal_schema=proposal_schema,
        intake_schema=intake_schema,
        operations={
            ("ADD_RECORD", 1): VerifiedOperation(
                name="ADD_RECORD",
                version=1,
                payload_schema=add_record_schema,
                implementation=add_record
            )
        }
    )
