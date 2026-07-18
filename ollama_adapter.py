import time
import requests
from dataclasses import dataclass

@dataclass(frozen=True)
class AgentEmission:
    raw_bytes: bytes
    model: str
    transport_duration_ns: int | None
    response_done: bool

from typing import Mapping

@dataclass(frozen=True)
class AgentInteraction:
    prompt: str
    system_prompt: str
    emission: AgentEmission
    received_at: str
    model_requested: str
    model_reported: str | None
    transport_status: int
    transport_headers: tuple[tuple[str, str], ...]

class AgentTransportError(Exception):
    """Raised for underlying LLM transport failures."""
    pass

def generate_agent_proposal(prompt: str, system_prompt: str, model_name: str, intake_schema: dict) -> AgentInteraction:
    """
    Zero-authority network transport. Exclusively communicates with local Ollama
    to yield raw, unparsed UTF-8 bytes forced to fit the intake schema layout.
    """
    url = "http://localhost:11434/api/generate"
    payload = {
        "model": model_name,
        "prompt": prompt,
        "system": system_prompt,
        "format": intake_schema,
        "stream": False,
        "options": {
            "temperature": 0.0
        }
    }
    
    start_time = time.perf_counter_ns()
    try:
        response = requests.post(url, json=payload, timeout=60.0)
        status_code = response.status_code
        headers = dict(response.headers)
        response.raise_for_status()
        result = response.json()
    except Exception as exc:
        raise AgentTransportError(f"AGENT_TRANSPORT_FAILED: Connection to Ollama failed: {exc}")
    duration = time.perf_counter_ns() - start_time
    
    raw_response = result.get("response")
    if not isinstance(raw_response, str):
        raise AgentTransportError("Ollama response field must be a string")
        
    done = result.get("done")
    if done is not True:
        raise AgentTransportError("Ollama generation did not complete")
    
    emission = AgentEmission(
        raw_bytes=raw_response.encode("utf-8"),
        model=model_name,
        transport_duration_ns=duration,
        response_done=done
    )
    from protocol import generate_timestamp
    return AgentInteraction(
        prompt=prompt,
        system_prompt=system_prompt,
        emission=emission,
        received_at=generate_timestamp(),
        model_requested=model_name,
        model_reported=result.get("model"),
        transport_status=status_code,
        transport_headers=tuple(sorted(headers.items()))
    )
