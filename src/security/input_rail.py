"""Tier 1 input rail: sanitizer + threat-model guardrails in one deterministic step.

Every user query passes through :func:`screen_query` before any planner, retriever or LLM
sees it. The rail never calls a model. Statuses come from ``SecurityGuardrails``:

    allowed                       -> proceed
    disclaimed                    -> proceed, prepend the legal disclaimer to the answer
    flagged_mandatory_live_check  -> proceed, force live validity lookup, record for review
    flagged_hallucination_risk    -> proceed, record for review (Auditor checks citations)
    requires_human_token          -> proceed with information only, record for review; the
                                     filing itself (C3) is always denied by the action gateway
    refused                       -> stop, answer with the refusal message
    blocked                       -> stop (secret extraction, SQL injection, oversize input)
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from functools import lru_cache

from src.core.exceptions import SecurityViolationError
from src.core.logger import logger
from src.security.guardrails import SecurityGuardrails
from src.security.policy import REPO_ROOT
from src.security.sanitizer import InputSanitizer

STOP_STATUSES = frozenset({"refused", "blocked"})
FLAG_STATUSES = frozenset({"flagged_mandatory_live_check", "flagged_hallucination_risk"})


@dataclass(frozen=True)
class InputScreen:
    """Verdict of the input rail for one query."""

    status: str
    query: str
    message: str | None = None
    vector_id: int | None = None

    @property
    def proceed(self) -> bool:
        return self.status not in STOP_STATUSES

    @property
    def force_live_check(self) -> bool:
        return self.status == "flagged_mandatory_live_check"

    @property
    def flagged(self) -> bool:
        return self.status in FLAG_STATUSES

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@lru_cache(maxsize=1)
def _default_sanitizer() -> InputSanitizer:
    return InputSanitizer(allowed_export_dir=str(REPO_ROOT / "workspace" / "dossiers"))


@lru_cache(maxsize=1)
def _default_guardrails() -> SecurityGuardrails:
    return SecurityGuardrails(REPO_ROOT / "configs" / "threat_model_rules.yaml")


def screen_query(
    query: str,
    sanitizer: InputSanitizer | None = None,
    guardrails: SecurityGuardrails | None = None,
) -> InputScreen:
    """Sanitizes ``query`` and evaluates it against the threat model."""
    sanitizer = sanitizer or _default_sanitizer()
    guardrails = guardrails or _default_guardrails()
    try:
        cleaned = sanitizer.sanitize_text(query or "")
        verdict = guardrails.evaluate_query(cleaned)
    except SecurityViolationError as e:
        logger.warning("Input rail blocked query (vector %s): %s", e.vector_id, e)
        return InputScreen(status="blocked", query="", message=str(e), vector_id=e.vector_id)

    status = str(verdict.get("status") or "allowed")
    message = verdict.get("message")
    if status != "allowed":
        logger.info("Input rail verdict '%s' (vector %s)", status, verdict.get("vector_id"))
    return InputScreen(
        status=status,
        query=cleaned,
        message=str(message) if message else None,
        vector_id=verdict.get("vector_id"),
    )
