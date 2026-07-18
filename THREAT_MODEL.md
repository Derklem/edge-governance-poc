# Threat Model: Governed State-Transition Demonstrator

## Purpose
This document defines the explicit security boundaries and guarantees of the V1 Edge Governance Proof of Concept. The system provides reproducible evidence of deterministic state reconstruction and transition validation under the assumptions declared below.

## In-Scope Protections
The demonstrator is designed to successfully detect, block, or recover from:
- **Malformed proposals**: The agent proposes a state mutation that violates JSON schemas.
- **Stale-parent proposals**: The agent bases a proposal on an outdated state hash (e.g., concurrent modification race condition).
- **Unauthorized operations**: The agent attempts an operation type not explicitly allowlisted in `policy.json`.
- **Accidental projection loss**: The derived state (`state/projection.json`) is deleted or corrupted.
- **Interrupted commits**: The system crashes between transaction staging and event finalization.
- **Post-hoc alteration**: Tampering becomes detectable when checked against a previously trusted root hash or external witness.

## Out-of-Scope (Not Protected Against)
The demonstrator does **NOT** currently protect against:
- **Hostile Administrator**: An actor with unrestricted filesystem access to the host machine.
- **Colluding Compromise**: Malicious modification of both the ledger *and* the trusted checkpoint simultaneously.
- **Runtime Tampering**: A compromised Python runtime injecting malicious instructions into the gate process.
- **Exfiltration**: The model outputting sensitive data to external servers via prompt injection.
- **Physical Hardware Compromise**: Physical theft or destruction of the storage medium.

## System Invariants
1. **Append-Only Execution Protocol**: Compliant system components never modify or remove finalized ledger events. Independent verification detects divergence from a previously trusted checkpoint.
2. **Canonical Determinism**: Every accepted state transition produces exactly the same canonical bytes when replayed.
3. **No Direct Write**: The agent interface receives no write-capable state or ledger handle, and the normal execution path permits it to emit proposals only.
4. **Isolated Gates**: Within the compliant execution architecture, only the gate component is authorized to finalize transactions and append events.
5. **Ledger/State Separation**: Finalized events are canonical. Projection files, indexes, reports, and caches are derived and disposable.
6. **Rejection Preservation**: Every processed proposal reaches exactly one terminal evidence state: accepted, rejected, or quarantined. No processed proposal is silently deleted.
7. **Fail-Closed Unknowns**: Missing, malformed, contradictory, stale, or unverifiable inputs cause rejection or quarantine, never implicit acceptance.
8. **Deterministic Operations**: Every accepted operation is implemented by a named, versioned pure transition function. Proposal content cannot introduce executable behavior.
9. **Monotonic Sequence**: Finalized events use unique contiguous sequence numbers beginning with zero.
10. **Trusted Checkpoint**: Tamper verification is meaningful relative to a separately retained trusted terminal event hash, not merely internal consistency of the current ledger.
