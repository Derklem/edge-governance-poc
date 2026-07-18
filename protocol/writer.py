from dataclasses import dataclass
from enum import Enum
from typing import Tuple, Callable, Any, Optional
from pathlib import Path
import os
import time
import json
import uuid
import jsonschema

from .environment import VerifiedProtocolEnvironment
from .policy import Decision, DecisionOutcome, evaluate_proposal, VerifiedStateSnapshot
from .errors import DecisionReason
from .canonical import compute_event_hash, compute_state_hash, canonical_json_bytes, compute_proposal_hash
from .replay import load_ledger_file, replay_ledger
from .parser import parse_secure_json
from .timestamp import validate_protocol_timestamp
from .gate import CanonicalProposal

class SubmissionStatus(str, Enum):
    INTAKE_REJECTED = "INTAKE_REJECTED"
    GATE_REJECTED = "GATE_REJECTED"
    POLICY_REJECTED_AND_COMMITTED = "POLICY_REJECTED_AND_COMMITTED"
    ACCEPTED_AND_COMMITTED = "ACCEPTED_AND_COMMITTED"
    STALE_DECISION = "STALE_DECISION"
    COMMIT_FAILED = "COMMIT_FAILED"
    COMMIT_INDETERMINATE = "COMMIT_INDETERMINATE"
    INVALID_DECISION = "INVALID_DECISION"

@dataclass(frozen=True)
class SubmissionResult:
    status: SubmissionStatus
    proposal_id: str | None
    proposal_hash: str | None
    committed_event_id: str | None
    committed_event_hash: str | None
    decision_reasons: Tuple[DecisionReason, ...]
    retryable: bool

class CommitError(Exception):
    pass

def _acquire_lock(lock_path: Path, timeout: float = 5.0) -> Tuple[int, str]:
    """Acquires a cross-platform lock via an exclusive lockfile, storing metadata."""
    start_time = time.time()
    token = str(uuid.uuid4())
    metadata = json.dumps({
        "pid": os.getpid(),
        "created_at": time.time(),
        "token": token
    }).encode("utf-8")
    
    while True:
        try:
            fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, metadata)
            os.fsync(fd)
            return fd, token
        except FileExistsError:
            if time.time() - start_time > timeout:
                raise TimeoutError(f"Could not acquire lock {lock_path} within {timeout} seconds")
            time.sleep(0.05)

def _release_lock(lock_path: Path, fd: int, token: str) -> None:
    os.close(fd)
    try:
        data = json.loads(lock_path.read_text(encoding="utf-8"))
        if data.get("token") == token:
            lock_path.unlink()
    except Exception:
        pass

def recover_stale_lock(lock_path: Path) -> None:
    """Explicit administrative procedure to remove a stale lock."""
    if lock_path.exists():
        lock_path.unlink()

def _verify_canonical_proposal(proposal: CanonicalProposal, env: VerifiedProtocolEnvironment) -> dict:
    try:
        parsed = parse_secure_json(proposal.canonical_bytes)
        if canonical_json_bytes(parsed) != proposal.canonical_bytes:
            raise ValueError("Proposal bytes are not canonical")
        
        jsonschema.validate(instance=parsed, schema=env.proposal_schema)
        
        computed_hash = compute_proposal_hash(parsed)
        if computed_hash != parsed["proposal_hash"] or computed_hash != proposal.proposal_hash:
            raise ValueError("Proposal hash mismatch")
            
        op_key = (parsed["operation"], 1)
        if op_key not in env.operations:
            raise ValueError("Unsupported operation in proposal")
            
        jsonschema.validate(instance=parsed["payload"], schema=env.operations[op_key].payload_schema)
        return parsed
    except Exception as exc:
        raise ValueError(f"Invalid proposal: {exc}") from exc

def commit_decision(
    decision: Decision,
    ledger_path: Path,
    trust: VerifiedProtocolEnvironment,
    clock: Callable[[], str],
    id_allocator: Callable[[int], str]
) -> SubmissionResult:
    
    lock_path = ledger_path.parent / (ledger_path.name + ".lock")
    fd, token = _acquire_lock(lock_path)
    
    try:
        # Zero-Trust: Verify the Proposal thoroughly
        try:
            parsed_proposal = _verify_canonical_proposal(decision.proposal, trust)
        except Exception:
            return SubmissionResult(
                status=SubmissionStatus.INVALID_DECISION,
                proposal_id=None, proposal_hash=decision.proposal.proposal_hash,
                committed_event_id=None, committed_event_hash=None,
                decision_reasons=(), retryable=False
            )
            
        # 1. Read actual canonical ledger head and recompute state
        events = load_ledger_file(ledger_path)
        if not events:
            return SubmissionResult(
                status=SubmissionStatus.COMMIT_FAILED,
                proposal_id=parsed_proposal["proposal_id"],
                proposal_hash=decision.proposal.proposal_hash,
                committed_event_id=None,
                committed_event_hash=None,
                decision_reasons=decision.reasons,
                retryable=False
            )
            
        current_state = replay_ledger(events, expected_manifest_hash=trust.expected_manifest_hash)
        actual_head_hash = compute_state_hash(current_state)
        head_event = events[-1]
        
        # Target ledger match
        if parsed_proposal["target_ledger_id"] != head_event["ledger_id"]:
            return SubmissionResult(
                status=SubmissionStatus.INVALID_DECISION,
                proposal_id=parsed_proposal["proposal_id"], proposal_hash=decision.proposal.proposal_hash,
                committed_event_id=None, committed_event_hash=None,
                decision_reasons=(), retryable=False
            )
        
        # 2. Under-lock Policy Re-evaluation
        snapshot = VerifiedStateSnapshot(current_state, actual_head_hash)
        if parsed_proposal["parent_state_hash"] != actual_head_hash:
            return SubmissionResult(
                status=SubmissionStatus.STALE_DECISION,
                proposal_id=parsed_proposal["proposal_id"], proposal_hash=decision.proposal.proposal_hash,
                committed_event_id=None, committed_event_hash=None,
                decision_reasons=(), retryable=True
            )
            
        fresh_decision = evaluate_proposal(decision.proposal, snapshot)
        
        if fresh_decision.outcome != decision.outcome or set(fresh_decision.reasons) != set(decision.reasons):
            return SubmissionResult(
                status=SubmissionStatus.INVALID_DECISION,
                proposal_id=parsed_proposal["proposal_id"], proposal_hash=decision.proposal.proposal_hash,
                committed_event_id=None, committed_event_hash=None,
                decision_reasons=(), retryable=False
            )
            
        # 3. Sequence and ID allocation
        new_sequence = head_event["sequence"] + 1
        new_event_id = id_allocator(new_sequence)
        if new_event_id != f"EVT_{new_sequence:012d}":
            raise ValueError(f"Allocator issued non-conformant ID: {new_event_id}")
            
        commit_timestamp = clock()
        validate_protocol_timestamp(commit_timestamp)
        
        # 4. Prepare Event
        new_event = {
            "schema_version": 1,
            "event_id": new_event_id,
            "sequence": new_sequence,
            "previous_event_hash": head_event["event_hash"],
            "parent_state_hash": actual_head_hash,
            "committed_at": commit_timestamp,
            "ledger_id": head_event["ledger_id"],
            "proposal_id": parsed_proposal["proposal_id"],
            "proposal_hash": decision.proposal.proposal_hash
        }
        
        if decision.outcome == DecisionOutcome.ACCEPTED:
            verified_op = trust.operations[(parsed_proposal["operation"], 1)]
            context = {"event_id": new_event_id}
            new_state = verified_op.implementation(current_state, parsed_proposal["payload"], context)
            
            new_event["event_type"] = "PROPOSAL_ACCEPTED"
            new_event["result_state_hash"] = compute_state_hash(new_state)
            new_event["operation"] = parsed_proposal["operation"]
            new_event["operation_version"] = 1
            new_event["normalized_payload"] = parsed_proposal["payload"]
        else:
            new_event["event_type"] = "PROPOSAL_REJECTED"
            new_event["result_state_hash"] = actual_head_hash
            new_event["failed_checks"] = [r.value for r in decision.reasons]
            
        new_event["event_hash"] = compute_event_hash(new_event)
        event_bytes = canonical_json_bytes(new_event)
        
        # 5. Pre-flight frozen replay validation
        candidate_events = list(events) + [new_event]
        try:
            candidate_state = replay_ledger(candidate_events, expected_manifest_hash=trust.expected_manifest_hash)
            if compute_state_hash(candidate_state) != new_event["result_state_hash"]:
                raise ValueError("Pre-flight replay resulted in mismatched state hash")
        except Exception as e:
            return SubmissionResult(
                status=SubmissionStatus.INVALID_DECISION,
                proposal_id=parsed_proposal["proposal_id"], proposal_hash=decision.proposal.proposal_hash,
                committed_event_id=None, committed_event_hash=None,
                decision_reasons=(), retryable=False
            )
            
        # 6. Write to events.jsonl
        try:
            with open(ledger_path, "ab") as f:
                f.write(event_bytes + b"\n")
                f.flush()
                os.fsync(f.fileno())
        except Exception as e:
            # Re-read ledger to see if append succeeded despite error
            try:
                check_events = load_ledger_file(ledger_path)
                if check_events and check_events[-1]["event_hash"] == new_event["event_hash"]:
                    # Successful despite error
                    pass
                else:
                    # Write definitely failed
                    return SubmissionResult(
                        status=SubmissionStatus.COMMIT_FAILED,
                        proposal_id=parsed_proposal["proposal_id"], proposal_hash=decision.proposal.proposal_hash,
                        committed_event_id=None, committed_event_hash=None,
                        decision_reasons=decision.reasons, retryable=True
                    )
            except Exception:
                # Ledger is unreadable or state ambiguous
                return SubmissionResult(
                    status=SubmissionStatus.COMMIT_INDETERMINATE,
                    proposal_id=parsed_proposal["proposal_id"], proposal_hash=decision.proposal.proposal_hash,
                    committed_event_id=None, committed_event_hash=None,
                    decision_reasons=decision.reasons, retryable=False
                )
            
        final_status = (SubmissionStatus.ACCEPTED_AND_COMMITTED 
                        if decision.outcome == DecisionOutcome.ACCEPTED 
                        else SubmissionStatus.POLICY_REJECTED_AND_COMMITTED)
                        
        return SubmissionResult(
            status=final_status,
            proposal_id=parsed_proposal["proposal_id"],
            proposal_hash=decision.proposal.proposal_hash,
            committed_event_id=new_event_id,
            committed_event_hash=new_event["event_hash"],
            decision_reasons=decision.reasons,
            retryable=False
        )
        
    finally:
        _release_lock(lock_path, fd, token)
