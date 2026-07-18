# Protocol V1 Specification: Event-Sourced State-Transition Protocol

**Protocol V1 is under implementation freeze control: existing semantics require explicit revision, but final ratification occurs only after schemas, replay, verification, and conformance tests pass.**

## Artifact Classification
### Normative
An implementation conforms to Protocol V1 when it satisfies the normative documents and reproduces all required conformance vectors:
* `PROTOCOL_V1.md`
* `SEMANTICS.md`
* JSON schemas (`state`, `proposal`, `transaction`, `event`)
* Operation registry definitions
* Protocol vectors and expected outputs

### Reference Implementation
The Python modules are the initial reference implementation, not the protocol itself:
* `canonical.py`
* `parser.py`
* `timestamp.py`
* `errors.py`
* (Later) `operations.py`, `replay.py`, `verify.py`

### Conformance Evidence
* Test reports, source hashes, demonstration receipts

## 1. Canonical Data Domain
- **Floats are prohibited.** All quantities must be integers.
- **Dictionary keys must be strings.** Non-string keys are explicitly rejected before serialization.
- **Timestamps must be UTC ISO-8601 strings:** `YYYY-MM-DDTHH:MM:SS.ffffffZ` (or exact seconds).
- **Duplicate keys are prohibited.** The secure JSON parser must throw an error if duplicate keys are encountered.

## 2. Hash Semantics
Three explicit hashes are tracked to prevent evidence corruption:
- `artifact_file_hash`: Exact stored bytes (SHA-256).
- `artifact_content_hash`: Canonical semantic object (SHA-256 of `canonical_json_bytes`).
- `event_hash`: Canonical event hash *excluding* its own `event_hash` field.

## 3. JSONL Ledger Execution Rules
- The ledger (`events.jsonl`) is UTF-8, no BOM, one event per line.
- Exactly one LF terminator per line. No blank lines. No partial final line.
- A truncated final line causes fail-closed termination (treated as an interrupted append).
- The final sequence must be monotonically contiguous from 0 (`GENESIS_CREATED`).

## 4. State Identity vs. Event History Identity
Two ledgers can produce the exact same final state, but the sequence of how they arrived there matters.
- `state_hash`: Represents the physical layout of the governed records.
- `terminal_event_hash`: Represents the complete chronological decision history.
- Trusted checkpoints must specify both.

## 5. Decision Time vs. Commit Time
Proposals move through the following lifecycle states before finalization:
1. `RECEIVED`
2. `VALIDATED`
3. `COMMIT_READY`
4. `COMMITTED` (or `REJECTED`, `QUARANTINED`)

## 6. Rejection Semantics
A rejected proposal produces a finalized rejection event.
- It advances the ledger chain (`previous_event_hash` updates).
- The `parent_state_hash` records the state at the time of rejection.
- The `result_state_hash` is identical to the `parent_state_hash` (state is unchanged).

## 7. Atomic Append Protocol
Appending is not merely a file write. It requires:
1. Stage complete candidate event to transaction file.
2. Flush and `fsync`.
3. Acquire exclusive ledger lock.
4. Verify parent state has not become stale while waiting for lock.
5. Append canonical bytes + `\n`.
6. Flush and `fsync` ledger.
7. Release lock, reconstruct state, and verify.

## 8. Original vs. Normalized Preservation
Original submitted proposals are stored separately from their normalized canonical forms. If a parser adversary submits a malformed artifact, the physical evidence is retained untouched.

## 9. Versioning
Event Zero must establish: `protocol_version`, `state_schema_version`, and `operation_registry_version`.
Every accepted event must identify its transition function version (e.g., `operation_version: 1`).
