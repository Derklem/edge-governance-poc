# Edge Governance Node (PoC) v0.1.0

A minimal, verifiable node implementation demonstrating the "Plural Authority" architecture. This repository proves that it is possible to build AI-governed systems where **the LLM holds exactly zero cryptographic authority**, and all transitions are protected by a deterministically verifiable, frozen protocol boundary.

## Architecture

The system is strictly divided into two layers:

1. **The Transport Adapter (`ollama_adapter.py`)**: An untrusted conduit to a local LLM. It translates human intent into unverified JSON proposals. It holds no keys, knows nothing of the ledger, and has no authority.
2. **The Protocol Boundary (`protocol/`)**: A sealed, deterministic validation and replay machine. It treats all adapter output as fundamentally hostile. It enforces canonical JSON generation, structural schema validation, protocol hashing, lock acquisition, and monotonic ledger appends.

### What is Guaranteed?
- **Zero Model Authority**: The LLM acts solely as a proposer. It cannot mutate state, bypass the ledger, or spoof identities.
- **Structural Integrity**: The boundary rejects structurally invalid model output immediately.
- **Verifiable History**: The entire state of the system is deterministically derived from an append-only, cryptographic JSONL ledger. Any node replaying the ledger will compute the exact same state and hashes.
- **Fail-Safe Writer**: The Writer enforces strict concurrency controls and atomic ledger commits, ensuring corrupted filesystem writes result in an indeterminate state rather than silently corrupting the ledger history.

### What is Not Guaranteed (Yet)?
- **Semantic Truth**: Schema-valid but semantically incorrect or hallucinated proposals can still pass the structural boundary. Semantic validation requires deterministic policy evaluation and human approval (currently simulated via the CLI REPL).
- **Network Consensus**: This PoC uses local filesystem locks for concurrency. It does not implement multi-node distributed consensus (BFT, Raft).
- **Cryptographic Signatures**: The PoC relies on cryptographic hashes and monotonic sequencing. It does not yet integrate public-key infrastructure (PKI) for signature verification.

## Getting Started

### Prerequisites
- Python 3.11+
- (Optional) [Ollama](https://ollama.ai/) running locally on port `11434` for live LLM generation.

### Installation

```bash
git clone https://github.com/EdgeGovernance/edge-governance-poc.git
cd edge-governance-poc
pip install -r requirements.txt
```

### Initializing a Ledger

Before running the node, you must cryptographically bootstrap the genesis block.

```bash
python node.py init
```
This generates an `events.jsonl` file representing the `GENESIS_CREATED` foundational state, securely bound to `protocol_manifest.v1.json`.

### Running the Node

Start the interactive REPL:

```bash
python node.py run
```
At the prompt, state an intent:
```text
node> We should add a record for Alice.
```
The node will contact Ollama to generate a structured proposal, push it through the Gate constraints, simulate Policy evaluation, and ask for Human Confirmation to commit the decision.

### Running Tests

The test suite includes comprehensive boundary fuzzing, hostile payload injection, concurrency corruption recovery, and schema strictness tests.

```bash
python -m pytest tests/
```

## Protocol Namespace

The `protocol/` directory represents **Release Candidate 1 (RC1)** of the Edge Governance Protocol. It is designed as a sealed library. The application layer (`node.py`, `ollama_adapter.py`) depends on `protocol/`, but the protocol never depends on the application layer.

## License
MIT License. See [LICENSE](LICENSE).
