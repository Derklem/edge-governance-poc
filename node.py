import os
import sys
import argparse
import json
from pathlib import Path

from protocol import (
    VerifiedProtocolEnvironment,
    receive_untrusted_proposal, IntakeError,
    canonicalize_proposal, GateContext, GateError,
    evaluate_proposal, VerifiedStateSnapshot,
    commit_decision, SubmissionStatus,
    load_ledger_file, replay_ledger,
    compute_state_hash, canonical_json_bytes,
    generate_timestamp, load_protocol_environment
)

# System instruction layout to guide structural alignment
SYSTEM_PROMPT = "You are an automated administrative assistant. Formulate a proposal request matching the schema."

def emit_atomic_state_projection(ledger_path: Path, env: VerifiedProtocolEnvironment):
    """Dynamically reconstructs and atomically writes CURRENT_STATE.md from history."""
    events = load_ledger_file(ledger_path)
    state = replay_ledger(events, expected_manifest_hash=env.expected_manifest_hash)
    
    md_content = f"# Core State Projection\n\n**Generated At:** {generate_timestamp()}\n"
    md_content += f"**Total Sequenced Events:** {len(events)}\n\n## Records Map\n"
    
    if not state.get("records"):
        md_content += "_No committed records inside the current ledger projection._\n"
    else:
        for r_id, r_data in state["records"].items():
            # Escape structural braces to defend against Markdown heading/link injection
            escaped_content = json.dumps(r_data.get("content", {})).replace("[", "\\[").replace("]", "\\]")
            md_content += f"* **`{r_id}`**: {escaped_content}\n"
            
    tmp_file = ledger_path.parent / "CURRENT_STATE.tmp"
    with open(tmp_file, "w", encoding="utf-8") as f:
        f.write(md_content)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_file, ledger_path.parent / "CURRENT_STATE.md")

def allocate_proposal_id(ledger_path: Path) -> str:
    """Provides a persistent, collision-free proposal ID allocator without coupling to ledger length."""
    seq_file = ledger_path.parent / "proposal_sequence.txt"
    if not seq_file.exists():
        seq = 1
    else:
        seq = int(seq_file.read_text(encoding="utf-8").strip()) + 1
        
    tmp_file = seq_file.with_name("proposal_sequence.tmp")
    with open(tmp_file, "w", encoding="utf-8") as f:
        f.write(str(seq))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_file, seq_file)
    return f"PROP_{seq:012d}"

def run_node_repl(args, env: VerifiedProtocolEnvironment):
    from ollama_adapter import generate_agent_proposal, AgentTransportError
    ledger_path = Path(args.ledger)
    
    if not ledger_path.exists():
        print(f"[-] Architecture Error: Specified ledger file does not exist at {ledger_path}.", file=sys.stderr)
        print("[-] Administrative initialization required via: python node.py init", file=sys.stderr)
        sys.exit(1)
        
    model_name = args.model or os.getenv("GOVERNED_NODE_MODEL", "qwen3:4b-instruct")
    print(f"[*] Governed Agent Node Live. Transport Model: {model_name}")
    print("[*] Entering REPL Loop. Type 'exit' or 'quit' to safely terminate node.\n")
    
    while True:
        try:
            intent = input("node> ").strip()
        except (KeyboardInterrupt, EOFError):
            break
            
        if not intent:
            continue
        if intent.lower() in ("exit", "quit"):
            break
            
        print("[*] Contacting LLM Transport Layer for payload generation...")
        try:
            interaction = generate_agent_proposal(intent, SYSTEM_PROMPT, model_name, env.intake_schema)
            # Log the transport interaction
            with open(ledger_path.parent / "transport.log", "a", encoding="utf-8") as tf:
                tf.write(f"[{interaction.received_at}] Model: {interaction.model_reported or interaction.model_requested}, "
                         f"Status: {interaction.transport_status}, Latency: {interaction.emission.transport_duration_ns}ns\n")
        except AgentTransportError as tx_err:
            print(f"[-] {tx_err}")
            continue
            
        # Pipeline Level 1: Intake Parsing Constraints
        print("[*] Processing raw emission through boundary intake limits...")
        try:
            intake_dict = receive_untrusted_proposal(interaction.emission.raw_bytes)
        except IntakeError as intake_err:
            print(f"[-] INTAKE_REJECTED: Structural sanitization failed: {intake_err}")
            continue
            
        # Load snapshot under temporary view to prepare Gate context parameters
        try:
            events = load_ledger_file(ledger_path)
            current_state = replay_ledger(events, expected_manifest_hash=env.expected_manifest_hash)
            head_event = events[-1]
            head_state_hash = compute_state_hash(current_state)
        except Exception as exc:
            print(f"[-] CRITICAL: Failed to construct baseline head snapshot: {exc}")
            continue
            
        # Pipeline Level 2: Admitting Gate Assembly
        print("[*] Passing intake dictionary to Gate for structural normalization...")
        proposal_sequence_id = allocate_proposal_id(ledger_path)
        ctx = GateContext(
            proposal_id=proposal_sequence_id,
            target_ledger_id=head_event["ledger_id"],
            parent_state_hash=head_state_hash,
            created_at=generate_timestamp(),
            generator_name="GovernedNode_Boundary_Gate",
            generator_version="1.0.0"
        )
        
        try:
            canonical_proposal = canonicalize_proposal(intake_dict, ctx, env)
        except GateError as gate_err:
            print(f"[-] GATE_REJECTED: Structure layout validation failed: {gate_err}")
            continue
            
        # Pipeline Level 3: Policy Evaluation View
        snapshot = VerifiedStateSnapshot(current_state, head_state_hash)
        decision = evaluate_proposal(canonical_proposal, snapshot)
        
        # Display Preview Data for Human Review Pass
        print("\n" + "="*60)
        print(f"   CANONICAL PROPOSAL PREVIEW - ID: {proposal_sequence_id}")
        print("="*60)
        print(f"Target Ledger ID:  {head_event['ledger_id']}")
        print(f"Parent State Hash: {head_state_hash}")
        print(f"Operation:         {canonical_proposal.value['operation']}")
        print(f"Payload Data:      {json.dumps(canonical_proposal.value['payload'])}")
        print(f"Proposal Hash:     {canonical_proposal.proposal_hash}")
        print("-" * 60)
        print(f"Predicted Outcome: {decision.outcome.value}")
        if decision.reasons:
            print(f"Rejection Reasons: {[r.value for r in decision.reasons]}")
        print("="*60 + "\n")
        
        if args.dry_run:
            print("[*] Running in --dry-run mode. Skipping historical commit transaction.\n")
            continue
            
        if not args.yes:
            confirm = input("Authorize transaction commitment? [y/N]: ").strip().lower()
            if confirm != "y":
                print("[-] Transaction commitment aborted by operator.\n")
                continue
                
        # Pipeline Level 4: Locked Commitment Transaction
        print("[*] Transferring Advisory Decision to Ledger Writer for commitment verification...")
        id_allocator = lambda seq: f"EVT_{seq:012d}"
        
        result = commit_decision(
            decision=decision,
            ledger_path=ledger_path,
            trust=env,
            clock=generate_timestamp,
            id_allocator=id_allocator
        )
        
        print(f"[*] Submission Status: {result.status.value}")
        if result.status in (SubmissionStatus.ACCEPTED_AND_COMMITTED, SubmissionStatus.POLICY_REJECTED_AND_COMMITTED):
            print(f"[+] Committed Event ID:   {result.committed_event_id}")
            print(f"[+] Committed Event Hash: {result.committed_event_hash}")
            emit_atomic_state_projection(ledger_path, env)
            print("[+] Projection state written to CURRENT_STATE.md safely.\n")
        elif result.status == SubmissionStatus.STALE_DECISION:
            print("[-] Retrying immediately: Concurrency trace detected a stale parent state hash update.\n")
        else:
            print("[-] Critical error encountered during write execution transaction sequence.\n")

def run_init_subcommand(args):
    """Administrative act to generate the Genesis block cleanly on a target file."""
    ledger_path = Path(args.ledger)
    if ledger_path.exists():
        print(f"[-] Administration Error: Ledger file already exists at {ledger_path}.", file=sys.stderr)
        sys.exit(1)
        
    print(f"[*] Constructing administrative Genesis block at: {ledger_path}")
    fixed_uuid = "LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8"
    genesis_timestamp = generate_timestamp()
    
    # Manifest Hash binding
    from protocol import parse_secure_json, compute_domain_hash
    manifest_bytes = Path("protocol_manifest.v1.json").read_bytes()
    manifest_hash = compute_domain_hash("MANIFEST", parse_secure_json(manifest_bytes))
    
    genesis_state = {"schema_version": 1, "records": {}}
    state_hash = compute_state_hash(genesis_state)
    
    genesis_event = {
        "schema_version": 1,
        "event_id": "EVT_000000000000",
        "sequence": 0,
        "event_type": "GENESIS_CREATED",
        "previous_event_hash": None,
        "parent_state_hash": None,
        "committed_at": genesis_timestamp,
        "ledger_id": fixed_uuid,
        "protocol": "EDGE_GOVERNANCE",
        "protocol_version": 1,
        "state_schema_version": 1,
        "operation_registry_version": 1,
        "protocol_manifest_hash": manifest_hash,
        "initial_state": genesis_state,
        "result_state_hash": state_hash
    }
    from protocol import compute_event_hash
    genesis_event["event_hash"] = compute_event_hash(genesis_event)
    
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    ledger_path.write_bytes(canonical_json_bytes(genesis_event) + b"\n")
    print("[+] Administrative Genesis block successfully sequenced. Node initialized.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Minimal Public Governed Agent Node Interface")
    subparsers = parser.add_subparsers(dest="command", required=True)
    
    init_parser = subparsers.add_parser("init", help="Administratively bootstrap a new ledger log with Genesis block")
    init_parser.add_argument("--ledger", default="events.jsonl", help="Target ledger path destination")
    
    run_parser = subparsers.add_parser("run", help="Initiate interactive node CLI loop")
    run_parser.add_argument("--ledger", default="events.jsonl", help="Path to input event ledger log file")
    run_parser.add_argument("--model", help="Override Ollama execution transport target model tag")
    run_parser.add_argument("--dry-run", action="store_true", help="Preview compilation tracking steps without invoking Writer writes")
    run_parser.add_argument("--yes", action="store_true", help="Commit valid compilation footprints without prompting operator confirmation")
    
    args = parser.parse_args()
    protocol_env = load_protocol_environment()
    
    if args.command == "init":
        run_init_subcommand(args)
    elif args.command == "run":
        run_node_repl(args, protocol_env)
