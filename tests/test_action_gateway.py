"""Tests for the deterministic C0-C4 action gateway (src/security/action_gateway.py)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast

import pytest

from src.security.action_gateway import (
    ALLOW,
    DENY,
    KILL_SWITCH_ENV,
    REQUIRE_APPROVAL,
    STATE_APPROVAL,
    STATE_CALLS,
    STATE_DENIALS,
    STATE_TAINTED,
    ActionGateway,
    make_adk_tool_callbacks,
    payload_hash,
)
from src.security.policy import load_action_policy
from src.security.token_gate import HumanTokenGate
from src.tools.public_service_portal import submit_portal_filing

if TYPE_CHECKING:
    from google.adk.agents.context import Context
    from google.adk.tools.base_tool import BaseTool

POLICY: dict[str, Any] = {
    "default": DENY,
    "class_rules": {"C0": ALLOW, "C1": ALLOW, "C2": REQUIRE_APPROVAL, "C3": DENY, "C4": DENY},
    "taint_max_class": "C1",
    "tools": {
        "read_corpus": {"class": "C0", "calls_max": 2},
        "web_lookup": {"class": "C0", "tainted_output": True},
        "draft_emit": {"class": "C1"},
        "email_send": {"class": "C2"},
        "file_portal": {"class": "C3"},
        "policy_update": {"class": "C4"},
    },
    "agents": {
        "reader": ["read_corpus", "web_lookup"],
        "executor": ["draft_emit", "email_send", "file_portal", "policy_update"],
    },
}


@pytest.fixture
def gateway() -> ActionGateway:
    return ActionGateway(policy=POLICY, token_gate=HumanTokenGate(token_expiry_seconds=60))


def test_c0_allowed_for_permitted_agent(gateway: ActionGateway) -> None:
    decision = gateway.authorize("reader", "read_corpus", {"q": "ví điện tử"})
    assert decision.verdict == ALLOW
    assert decision.action_class == "C0"


def test_unknown_tool_and_unknown_agent_are_denied(gateway: ActionGateway) -> None:
    assert gateway.authorize("reader", "rm_rf", {}).verdict == DENY
    assert gateway.authorize("stranger", "read_corpus", {}).verdict == DENY


def test_least_privilege_blocks_tools_outside_agent_allowlist(gateway: ActionGateway) -> None:
    decision = gateway.authorize("reader", "email_send", {"to": "x@example.com"})
    assert decision.verdict == DENY
    assert "not permitted" in decision.reason


def test_c3_and_c4_always_denied_even_with_token(gateway: ActionGateway) -> None:
    assert gateway.token_gate is not None
    token = gateway.token_gate.generate_token("file_portal", "filing")
    assert gateway.authorize("executor", "file_portal", {}, approval_token=token).verdict == DENY
    assert gateway.authorize("executor", "policy_update", {"k": "v"}).verdict == DENY


def test_budget_is_enforced_per_counter(gateway: ActionGateway) -> None:
    counts: dict[str, int] = {}
    for _ in range(2):
        assert gateway.authorize("reader", "read_corpus", {}, call_counts=counts).allowed
    third = gateway.authorize("reader", "read_corpus", {}, call_counts=counts)
    assert third.verdict == DENY
    assert "budget" in third.reason
    # A fresh session has its own budget.
    assert gateway.authorize("reader", "read_corpus", {}, call_counts={}).allowed


def test_c2_requires_token_bound_to_exact_payload(gateway: ActionGateway) -> None:
    args = {"to": "phapche@example.com", "body": "Hồ sơ tuân thủ"}
    assert gateway.authorize("executor", "email_send", args).verdict == REQUIRE_APPROVAL

    assert gateway.token_gate is not None
    token = gateway.token_gate.generate_token(
        "email_send", "send dossier", payload_hash=payload_hash("email_send", args)
    )
    tampered = dict(args, to="attacker@example.com")
    assert gateway.authorize("executor", "email_send", tampered, approval_token=token).verdict == (
        DENY
    )

    token2 = gateway.token_gate.generate_token(
        "email_send", "send dossier", payload_hash=payload_hash("email_send", args)
    )
    assert gateway.authorize("executor", "email_send", args, approval_token=token2).allowed
    # One-time use.
    assert gateway.authorize("executor", "email_send", args, approval_token=token2).verdict == DENY


def test_tainted_session_cannot_drive_c2(gateway: ActionGateway) -> None:
    decision = gateway.authorize("executor", "email_send", {"to": "a"}, tainted=True)
    assert decision.verdict == DENY
    assert "tainted" in decision.reason
    assert gateway.authorize("executor", "draft_emit", {}, tainted=True).allowed


def test_kill_switch_denies_everything(
    gateway: ActionGateway, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(KILL_SWITCH_ENV, "1")
    assert gateway.authorize("reader", "read_corpus", {}).verdict == DENY


def test_audit_trail_is_hash_chained(gateway: ActionGateway) -> None:
    gateway.authorize("reader", "read_corpus", {})
    gateway.authorize("reader", "email_send", {})
    first, second = list(gateway.audit_trail)
    assert first["prev_hash"] == "genesis"
    assert second["prev_hash"] == first["entry_hash"]


def test_missing_policy_file_fails_closed(tmp_path: Any) -> None:
    policy = load_action_policy(tmp_path / "missing.yaml")
    gw = ActionGateway(policy=policy)
    assert gw.authorize("LawGraphAgent", "query_lawgraph", {}).verdict == DENY


def test_repository_policy_classifies_every_registered_tool() -> None:
    import src.tools as tools

    gw = ActionGateway(policy=load_action_policy())
    registered = [getattr(tools, name).name for name in tools.__all__ if name.endswith("_TOOL")]
    assert registered
    unclassified = [name for name in registered if gw.action_class(name) is None]
    assert unclassified == []
    assert gw.action_class("submit_portal_filing") == "C3"


def test_adk_callbacks_block_and_record_denials(gateway: ActionGateway) -> None:
    before, after = make_adk_tool_callbacks("reader", gateway)
    state: dict[str, Any] = {}
    ctx = cast("Context", SimpleNamespace(state=state))

    def tool(name: str) -> BaseTool:
        return cast("BaseTool", SimpleNamespace(name=name))

    assert before(tool("read_corpus"), {}, ctx) is None
    assert state[STATE_CALLS] == {"reader:read_corpus": 1}

    after(tool("web_lookup"), {}, ctx, {"hits": []})
    assert state[STATE_TAINTED] is True

    blocked = before(tool("email_send"), {"to": "x"}, ctx)
    assert blocked is not None and blocked["status"] == DENY
    assert state[STATE_DENIALS][0]["tool"] == "email_send"


def test_adk_callback_reads_approval_from_state_not_args(gateway: ActionGateway) -> None:
    before, _ = make_adk_tool_callbacks("executor", gateway)
    args = {"to": "phapche@example.com"}
    assert gateway.token_gate is not None
    token = gateway.token_gate.generate_token(
        "email_send", "send", payload_hash=payload_hash("email_send", args)
    )
    tool = cast("BaseTool", SimpleNamespace(name="email_send"))

    # A token smuggled into model-generated args is ignored.
    smuggled = before(
        tool, dict(args, approval_token=token), cast("Context", SimpleNamespace(state={}))
    )
    assert smuggled is not None and smuggled["status"] == REQUIRE_APPROVAL

    ctx = cast("Context", SimpleNamespace(state={STATE_APPROVAL: token}))
    assert before(tool, args, ctx) is None


def test_portal_filing_is_denied_and_staged() -> None:
    result = submit_portal_filing(
        enterprise_id="0101234567",
        service_code="SBV-TGTT-01",
        dossier_title="Cấp phép trung gian thanh toán",
        provisions=["52/2024/ND-CP"],
        approver_token="CONFIRM-FAKE",
    )
    assert result["status"] == "DENIED_ESCALATED"
    assert result["action_class"] == "C3"
    assert len(result["transaction_hash"]) == 64


def test_portal_filing_hash_is_deterministic() -> None:
    kwargs: dict[str, Any] = {
        "enterprise_id": "0101234567",
        "service_code": "SBV-TGTT-01",
        "dossier_title": "Cấp phép",
        "provisions": ["52/2024/ND-CP"],
    }
    assert (
        submit_portal_filing(**kwargs)["transaction_hash"]
        == submit_portal_filing(**kwargs)["transaction_hash"]
    )
