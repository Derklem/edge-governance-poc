import os
import tempfile
from pathlib import Path

import pytest
from protocol.parser import ingest_artifact, MAX_ARTIFACT_BYTES
from protocol.errors import ProtocolError, ErrorCode

def test_ingest_valid_artifact():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "valid.json"
        path.write_bytes(b'{"foo": "bar"}')
        
        artifact = ingest_artifact(path, "STATE")
        assert artifact.parsed_value == {"foo": "bar"}
        assert artifact.size_bytes == len(b'{"foo": "bar"}')
        assert artifact.source_path == str(path.resolve())

def test_ingest_symlink_rejected():
    with tempfile.TemporaryDirectory() as tmpdir:
        target = Path(tmpdir) / "target.json"
        target.write_bytes(b'{"foo": "bar"}')
        
        symlink = Path(tmpdir) / "symlink.json"
        try:
            os.symlink(target, symlink)
        except OSError:
            pytest.skip("Symlinks not supported on this OS/filesystem")
        
        with pytest.raises(ProtocolError) as exc:
            ingest_artifact(symlink, "STATE")
        assert exc.value.code == ErrorCode.ARTIFACT_SYMLINK_PROHIBITED

def test_ingest_directory_rejected():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "directory.json"
        path.mkdir()
        
        with pytest.raises(ProtocolError) as exc:
            ingest_artifact(path, "STATE")
        assert exc.value.code == ErrorCode.ARTIFACT_NOT_REGULAR_FILE

def test_ingest_too_large_rejected():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "large.json"
        # Write exactly MAX_ARTIFACT_BYTES + 1
        with path.open("wb") as f:
            f.write(b"a" * (MAX_ARTIFACT_BYTES + 1))
            
        with pytest.raises(ProtocolError) as exc:
            ingest_artifact(path, "STATE")
        assert exc.value.code == ErrorCode.ARTIFACT_TOO_LARGE

def test_duplicate_keys_rejected():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "dup.json"
        path.write_bytes(b'{"a": 1, "a": 2}')
        
        with pytest.raises(ProtocolError) as exc:
            ingest_artifact(path, "PROPOSAL")
        assert exc.value.code == ErrorCode.JSON_DUPLICATE_KEY

def test_invalid_utf8_rejected():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "invalid.json"
        path.write_bytes(b'{"a": "\xff"}')
        
        with pytest.raises(ProtocolError) as exc:
            ingest_artifact(path, "PROPOSAL")
        assert exc.value.code == ErrorCode.JSON_INVALID_UTF8

def test_invalid_json_syntax_rejected():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "syntax.json"
        path.write_bytes(b'{"a": }')
        
        with pytest.raises(ProtocolError) as exc:
            ingest_artifact(path, "PROPOSAL")
        assert exc.value.code == ErrorCode.JSON_INVALID_SYNTAX

def test_canonical_domain_validation_called():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "float.json"
        path.write_bytes(b'{"a": 1.2}')
        
        with pytest.raises(ProtocolError) as exc:
            ingest_artifact(path, "PROPOSAL")
        assert exc.value.code == ErrorCode.CANONICAL_FLOAT_FORBIDDEN
