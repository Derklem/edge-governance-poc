from dataclasses import dataclass
from enum import Enum
from typing import Tuple, Mapping, Any

from .gate import CanonicalProposal
from .errors import DecisionReason

class DecisionOutcome(str, Enum):
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"

@dataclass(frozen=True)
class VerifiedStateSnapshot:
    state: Mapping[str, Any]
    state_hash: str

@dataclass(frozen=True)
class Decision:
    outcome: DecisionOutcome
    proposal: CanonicalProposal
    reasons: Tuple[DecisionReason, ...]
    evaluated_parent_state_hash: str
    policy_version: int

def evaluate_proposal(canonical_proposal: CanonicalProposal, snapshot: VerifiedStateSnapshot) -> Decision:
    """
    Deterministically evaluates a canonical proposal against the verified state.
    Returns an immutable Decision bounded to the specific evaluated_parent_state_hash.
    """
    operation = canonical_proposal.value["operation"]
    payload = canonical_proposal.value["payload"]
    reasons = []

    if canonical_proposal.value["parent_state_hash"] != snapshot.state_hash:
        raise ValueError("Proposal parent_state_hash does not match the evaluated state hash")

    if operation == "ADD_RECORD":
        record_id = payload["record_id"]
        if "records" in snapshot.state and record_id in snapshot.state["records"]:
            reasons.append(DecisionReason.RECORD_ALREADY_EXISTS)
            
    # Add other operations' preconditions here in the future

    if reasons:
        return Decision(
            outcome=DecisionOutcome.REJECTED,
            proposal=canonical_proposal,
            reasons=tuple(reasons),
            evaluated_parent_state_hash=snapshot.state_hash,
            policy_version=1
        )
        
    return Decision(
        outcome=DecisionOutcome.ACCEPTED,
        proposal=canonical_proposal,
        reasons=(),
        evaluated_parent_state_hash=snapshot.state_hash,
        policy_version=1
    )
