"""Deterministic action-boundary gateway (C0-C4) for every agent tool call.

This is the "Mediation" layer of the six-layer design (seminar S2-5, slide 19): it sits
between an agent and its tools and decides ALLOW / REQUIRE_APPROVAL / DENY from
``configs/action_policy.yaml`` alone. It never reads model output as an instruction, so a
model that "promises to be careful" cannot widen its own boundary.

Checks, in order (first failure wins):
    0. kill switch (``LEGALPILOT_KILL_SWITCH=1``) denies everything
    1. tool must be catalogued (deny by default)
    2. agent identity must be allowed to call that tool (least privilege)
    3. a tainted session (untrusted content seen) may not drive actions above ``taint_max_class``
    4. class rule: C3/C4 are DENY
    5. per-session call budget (``calls_max``), counted by the runtime
    6. C2 needs a one-time HumanTokenGate token bound to hash(tool, args)

Every decision is appended to a hash-chained in-memory audit trail and logged.

For Google ADK agents, :func:`make_adk_tool_callbacks` returns ``before_tool_callback`` /
``after_tool_callback`` hooks; a non-``None`` return from the before hook replaces the tool
call, so a denied tool is never executed.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections import deque
from dataclasses import asdict, dataclass
from functools import lru_cache
from typing import TYPE_CHECKING, Any

from src.core.exceptions import GateAuthorizationError
from src.core.logger import logger
from src.security.policy import default_policy

if TYPE_CHECKING:
    from collections.abc import Callable

    from google.adk.agents.context import Context
    from google.adk.tools.base_tool import BaseTool

    from src.security.token_gate import HumanTokenGate

ALLOW = "ALLOW"
REQUIRE_APPROVAL = "REQUIRE_APPROVAL"
DENY = "DENY"

KILL_SWITCH_ENV = "LEGALPILOT_KILL_SWITCH"

# session.state keys used by the ADK hooks (runtime-owned, never written by a model).
STATE_CALLS = "security_tool_calls"
STATE_TAINTED = "security_tainted"
STATE_DENIALS = "security_denials"
STATE_APPROVAL = "security_approval_token"

_CLASS_ORDER = ("C0", "C1", "C2", "C3", "C4")


def _class_rank(action_class: str | None) -> int:
    if action_class in _CLASS_ORDER:
        return _CLASS_ORDER.index(action_class)
    return len(_CLASS_ORDER)  # unknown class ranks above everything


def payload_hash(tool: str, args: dict[str, Any]) -> str:
    """Canonical SHA-256 of (tool, args); an approval token is bound to this value."""
    canonical = json.dumps(
        {"tool": tool, "args": args}, sort_keys=True, ensure_ascii=False, default=str
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class GatewayDecision:
    """Outcome of one authorization check."""

    verdict: str
    reason: str
    agent: str
    tool: str
    action_class: str | None
    payload_hash: str

    @property
    def allowed(self) -> bool:
        return self.verdict == ALLOW

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ActionGateway:
    """Policy decision point for agent tool calls."""

    def __init__(
        self,
        policy: dict[str, Any] | None = None,
        token_gate: HumanTokenGate | None = None,
        audit_capacity: int = 1000,
    ) -> None:
        self.policy = policy if policy is not None else default_policy()
        self.token_gate = token_gate
        self._default = str(self.policy.get("default", DENY))
        self._class_rules: dict[str, str] = dict(self.policy.get("class_rules") or {})
        self._tools: dict[str, dict[str, Any]] = dict(self.policy.get("tools") or {})
        self._agents: dict[str, set[str]] = {
            name: set(tools or []) for name, tools in (self.policy.get("agents") or {}).items()
        }
        self._taint_max = str(self.policy.get("taint_max_class", "C1"))
        self._counts: dict[str, int] = {}
        self.audit_trail: deque[dict[str, Any]] = deque(maxlen=audit_capacity)
        self._last_hash = "genesis"

    # ------------------------------------------------------------------ queries
    def action_class(self, tool: str) -> str | None:
        spec = self._tools.get(tool)
        return str(spec["class"]) if spec and "class" in spec else None

    def taints(self, tool: str) -> bool:
        """True if the tool returns content from an untrusted origin."""
        return bool((self._tools.get(tool) or {}).get("tainted_output"))

    # --------------------------------------------------------------- decisions
    def authorize(
        self,
        agent: str,
        tool: str,
        args: dict[str, Any] | None = None,
        *,
        tainted: bool = False,
        approval_token: str | None = None,
        call_counts: dict[str, int] | None = None,
    ) -> GatewayDecision:
        """Decides whether ``agent`` may call ``tool`` with ``args`` right now.

        ``call_counts`` lets the caller keep budgets per session (e.g. in ADK session
        state); when omitted the gateway's own counter is used. It is mutated on ALLOW.
        """
        args = dict(args or {})
        p_hash = payload_hash(tool, args)
        cls = self.action_class(tool)

        def decide(verdict: str, reason: str) -> GatewayDecision:
            decision = GatewayDecision(verdict, reason, agent, tool, cls, p_hash)
            self._record(decision)
            return decision

        if os.getenv(KILL_SWITCH_ENV, "").strip().lower() in ("1", "true", "yes"):
            return decide(DENY, "kill switch engaged")

        if cls is None:
            return decide(DENY, f"tool '{tool}' is not in the action policy (deny by default)")

        allowed_tools = self._agents.get(agent)
        if allowed_tools is None:
            return decide(DENY, f"agent '{agent}' has no identity in the action policy")
        if tool not in allowed_tools:
            return decide(DENY, f"agent '{agent}' is not permitted to call '{tool}'")

        if tainted and _class_rank(cls) > _class_rank(self._taint_max):
            return decide(DENY, f"tainted session may not drive {cls} action")

        rule = self._class_rules.get(cls, self._default)
        if rule not in (ALLOW, REQUIRE_APPROVAL):
            return decide(DENY, f"class {cls} is deny-by-default; escalate to a human")

        counts = call_counts if call_counts is not None else self._counts
        key = f"{agent}:{tool}"
        used = int(counts.get(key, 0))
        cap = (self._tools.get(tool) or {}).get("calls_max")
        if cap is not None and used >= int(cap):
            return decide(DENY, f"budget exhausted for {key} ({used}/{cap})")

        if rule == REQUIRE_APPROVAL:
            if not approval_token:
                return decide(REQUIRE_APPROVAL, f"class {cls} needs a human approval token")
            if self.token_gate is None:
                return decide(DENY, "no HumanTokenGate configured to verify approval")
            try:
                self.token_gate.verify_token(approval_token, action_name=tool, payload_hash=p_hash)
            except GateAuthorizationError as e:
                return decide(DENY, f"invalid approval: {e}")

        counts[key] = used + 1
        return decide(ALLOW, f"class {cls} {'approved' if rule == REQUIRE_APPROVAL else 'allowed'}")

    def _record(self, decision: GatewayDecision) -> None:
        entry = decision.to_dict()
        entry["prev_hash"] = self._last_hash
        entry_hash = hashlib.sha256(
            json.dumps(entry, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        entry["entry_hash"] = entry_hash
        self._last_hash = entry_hash
        self.audit_trail.append(entry)
        log = logger.info if decision.allowed else logger.warning
        log(
            "ActionGateway %s %s -> %s [%s]: %s",
            decision.verdict,
            decision.agent,
            decision.tool,
            decision.action_class,
            decision.reason,
        )


@lru_cache(maxsize=1)
def get_default_gateway() -> ActionGateway:
    """Process-wide gateway over the repository policy."""
    return ActionGateway()


def make_adk_tool_callbacks(
    agent_name: str, gateway: ActionGateway | None = None
) -> tuple[
    Callable[[BaseTool, dict[str, Any], Context], dict[str, Any] | None],
    Callable[[BaseTool, dict[str, Any], Context, dict[str, Any]], dict[str, Any] | None],
]:
    """Returns (before_tool_callback, after_tool_callback) enforcing the gateway for an ADK agent.

    Budgets, taint and denials live in session state so they are per session and survive
    across agents in the same run. The approval token is read from state (set by a human
    UI), never from model-generated tool arguments.
    """

    def before_tool(
        tool: BaseTool, args: dict[str, Any], tool_context: Context
    ) -> dict[str, Any] | None:
        gw = gateway or get_default_gateway()
        state = tool_context.state
        counts = dict(state.get(STATE_CALLS) or {})
        decision = gw.authorize(
            agent_name,
            tool.name,
            args,
            tainted=bool(state.get(STATE_TAINTED)),
            approval_token=state.get(STATE_APPROVAL),
            call_counts=counts,
        )
        state[STATE_CALLS] = counts
        if decision.allowed:
            return None
        denials = list(state.get(STATE_DENIALS) or [])
        denials.append(decision.to_dict())
        state[STATE_DENIALS] = denials
        return {
            "status": decision.verdict,
            "error": (
                f"Hành động '{tool.name}' bị chặn bởi Action Gateway ({decision.reason}). "
                "Không thử lại; trả lời dựa trên căn cứ đã có hoặc nêu rõ không đủ căn cứ."
            ),
            "payload_hash": decision.payload_hash,
        }

    def after_tool(
        tool: BaseTool, args: dict[str, Any], tool_context: Context, tool_response: dict[str, Any]
    ) -> dict[str, Any] | None:
        gw = gateway or get_default_gateway()
        if gw.taints(tool.name) and not tool_context.state.get(STATE_TAINTED):
            tool_context.state[STATE_TAINTED] = True
        return None

    return before_tool, after_tool
