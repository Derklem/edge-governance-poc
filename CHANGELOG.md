# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-07-16

### Added
- **Protocol Namespace (`protocol/`)**: Complete isolation of the deterministic RC1 boundary layer.
- **Strict Transport Boundaries**: `ollama_adapter.py` acts as a zero-authority pure byte conduit.
- **Admitting Gate (`protocol/gate.py`)**: Strict canonicalization and JSON schema enforcement over hostile proposals.
- **Deterministic Replay (`protocol/replay.py`)**: Re-derivation of system state from verifiable cryptographic hashes.
- **Fail-Safe Writer (`protocol/writer.py`)**: File-system-based strict locking and atomic crash-safe appends.
- **Golden Ledger**: Pre-calculated canonical event history for immutability verification testing.
- **Comprehensive Test Suite**: Over 90 tests ensuring cryptographic, structural, and semantic integrity.

### Changed
- Refactored all node code into two layers: deterministic protocol and untrusted environment.
- Proposal sequence IDs migrated back to cryptographic non-colliding variants.

### Security
- Introduced `SECURITY.md` defining strict cryptographic boundaries and responsible disclosure parameters.
- Demonstrated immediate structural failure against nine distinct hallucinated hostile adapter emissions.
