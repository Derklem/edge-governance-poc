# Edge Governance Protocol V1: Semantic Definitions

This document defines the strict vocabulary of the protocol to prevent conceptual divergence across modules or external adaptations.

---

### Proposal
An untrusted request to invoke exactly one registered transition.

### Evaluation
The process of determining if a Proposal is legal (e.g., verifying schemas, policy rules, and state freshness).

### Decision
The outcome of an Evaluation (`ACCEPTED`, `REJECTED`, or `QUARANTINED`), staged as a Transaction before finalization.

### Transition
Assuming a legal Proposal, the named deterministic state change (effect) produced by an operation function.

### State
The deterministic projection produced from replaying all accepted transitions.

### Projection
A disposable optimization whose loss never destroys canonical history. It is re-generated from the Ledger.

### Ledger
The canonical protocol history under the declared trust model (`events.jsonl`).

### Event
A canonical finalized record in the ledger. An event records either protocol initialization or the terminal decision associated with one proposal.

### Malformed Artifact
Input that cannot be interpreted under Protocol V1 (e.g., invalid JSON, duplicate keys, schema violations). It never enters the canonical ledger, but its physical bytes may be stored in an evidence envelope.

### Quarantined
Ambiguity where the system cannot safely determine the terminal outcome (e.g., interrupted writes, external checkpoint divergence). Requires operator intervention.

### Operation
A versioned, pure instruction (like a CPU instruction) that satisfies `new_state = transition(old_state, payload)`. It contains no side effects, globals, clocks, randomness, or filesystem/LLM calls.
