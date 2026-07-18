# Security Policy

## Supported Versions

Currently, the Edge Governance Protocol is in a Proof of Concept (PoC) phase.

| Version | Supported          |
| ------- | ------------------ |
| v0.1.x  | :white_check_mark: |
| < v0.1  | :x:                |

## Threat Model & Guarantees

This repository demonstrates the **Plural Authority** paradigm. The core security property is:
**The LLM Transport layer (`ollama_adapter.py`) holds exactly zero cryptographic or administrative authority over the system state.**

We consider the following to be out-of-scope for the PoC boundary:
1. Semantic Hallucinations: If an LLM fabricates a structurally valid `ADD_RECORD` payload, the Protocol layer will pass it to the Policy engine. The boundary strictly enforces *structure*, not *truth*.
2. Network Partitioning: This node operates on local disk files. It does not implement multi-node consensus (BFT/Raft).
3. Cryptographic Signatures: Node identity is maintained by monotonic ledger sequencing and cryptographic hashing, not PKI signatures.

## Reporting a Vulnerability

If you discover a vulnerability where the unverified adapter layer can successfully mutate the canonical ledger without passing deterministic structural checks, please open a GitHub Issue or reach out privately.

For architectural flaws demonstrating a breach in the `protocol/` layer boundaries:
1. Include a reproducible JSONL injection or python unit test.
2. We will triage and assign a CVE if it violates the stated threat model.
