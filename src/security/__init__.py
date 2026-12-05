"""Security module: input rail, action gateway, answer/output gates and human token gate.

Layers (seminar S2-5, slide 19-20), all enforced outside the prompt:
    Tier 1 input rail   -> input_rail.screen_query (sanitizer + guardrails)
    Tier 2 action rail  -> action_gateway.ActionGateway (C0-C4 per configs/action_policy.yaml)
    Tier 3 output gate  -> answer_gate.gate_answer (citation grounding, LegalOrchestrator)
                           escalation.EscalationPolicy (triggers, fail closed, escalation case)
    Human gate          -> token_gate.HumanTokenGate (one-time token bound to payload hash)
"""

from src.security.action_gateway import ActionGateway, GatewayDecision, get_default_gateway
from src.security.answer_gate import ABSTAIN_MSG, gate_answer
from src.security.escalation import EscalationPolicy
from src.security.guardrails import SecurityGuardrails
from src.security.input_rail import InputScreen, screen_query
from src.security.sanitizer import InputSanitizer
from src.security.token_gate import HumanTokenGate

__all__ = [
    "ABSTAIN_MSG",
    "ActionGateway",
    "EscalationPolicy",
    "GatewayDecision",
    "HumanTokenGate",
    "InputSanitizer",
    "InputScreen",
    "SecurityGuardrails",
    "gate_answer",
    "get_default_gateway",
    "screen_query",
]
