"""Output gate + escalation policy (Tier 3) for LegalPilot-VN.

After the Drafter/Auditor loop, :class:`EscalationPolicy` checks the *final answer*
against the validity oracle with deterministic rules only (no LLM):

    NO_ACTIVE_PROVISION       nothing in force left to ground the answer
    EMPTY_ANSWER              the drafter produced nothing
    UNVERIFIED_AFTER_RETRIES  the Claim Auditor still rejects after the retry budget
    REVOKED_CITATION          the answer relies on an instrument the oracle marks inactive
                              (a sentence that *says* it was revoked/replaced is fine)
    UNRESOLVED_CITATION       the answer cites an instrument that is neither audited nor named
                              by an audited provision (title / AMENDS / GUIDES)
    ACTION_DENIED             the gateway denied a tool call in this session

plus the input-side triggers from :func:`EscalationPolicy.evaluate_input`. Each trigger maps
to ``fail_closed`` (withhold the answer, open a case: human-in-the-loop) or ``review``
(deliver, record a case: human-on-the-loop) in ``configs/action_policy.yaml``. Unknown
triggers fail closed.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

from src.core.statute_status import is_active_status
from src.memory.state_models import EscalationCase, EscalationTrigger
from src.security.policy import default_policy

if TYPE_CHECKING:
    from src.security.input_rail import InputScreen

FAIL_CLOSED = "fail_closed"
REVIEW = "review"

LOCAL_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

DEFAULT_FAIL_CLOSED_MESSAGE = (
    "Tôi không đủ căn cứ để trả lời. Câu hỏi đã được chuyển cho chuyên viên pháp chế "
    "rà soát (mã hồ sơ: {case_id}, hạn xử lý: {due})."
)

# Instrument numbers such as 52/2024/NĐ-CP, 17/2024/TT-NHNN, 32/2024/QH15.
_DOC_ID_RE = re.compile(r"\b\d{1,4}/\d{4}/[A-Za-zĐđ][A-Za-zĐđ0-9]*(?:-[A-Za-zĐđ0-9]+)*")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?;])\s+|\n+")
# A sentence containing one of these is *reporting* the revocation, not relying on the text.
_REVOCATION_MARKERS = (
    "hết hiệu lực",
    "bãi bỏ",
    "thay thế",
    "không còn hiệu lực",
    "không áp dụng",
    "revoked",
    "superseded",
    "repealed",
)


def citation_key(doc_id: str) -> str:
    """Normalizes an instrument number for comparison (52/2024/NĐ-CP == 52/2024/nd-cp)."""
    key = str(doc_id or "").strip().upper().replace("Đ", "D").replace(" ", "")
    key = re.sub(r"_\d+$", "", key)  # article-suffixed ids from the benchmark export
    return key.rstrip(".,;:)")


def extract_cited_doc_ids(text: str) -> list[str]:
    """Instrument numbers cited in ``text``, in order of first appearance."""
    seen: dict[str, str] = {}
    for match in _DOC_ID_RE.findall(text or ""):
        seen.setdefault(citation_key(match), match)
    return list(seen.values())


def _is_inactive(clause: dict[str, Any]) -> bool:
    if clause.get("superseded_by"):
        return True
    return not is_active_status(clause.get("status"), clause.get("revoked_by"))


def add_business_days(start: datetime, days: int) -> datetime:
    """Adds ``days`` working days (Mon-Fri), keeping the time of day."""
    current = start
    remaining = max(days, 0)
    while remaining > 0:
        current += timedelta(days=1)
        if current.weekday() < 5:
            remaining -= 1
    return current


class EscalationPolicy:
    """Deterministic escalation triggers, case building and the fail-closed answer."""

    def __init__(self, policy: dict[str, Any] | None = None) -> None:
        esc = (policy if policy is not None else default_policy()).get("escalation") or {}
        self.trigger_actions: dict[str, str] = dict(esc.get("triggers") or {})
        self.sla_business_days = int(esc.get("sla_business_days", 1))
        self.message_template = str(esc.get("fail_closed_message") or DEFAULT_FAIL_CLOSED_MESSAGE)

    # ----------------------------------------------------------------- triggers
    def action_for(self, code: str) -> str:
        action = self.trigger_actions.get(code, FAIL_CLOSED)
        return action if action in (FAIL_CLOSED, REVIEW) else FAIL_CLOSED

    def trigger(self, code: str, detail: str = "") -> EscalationTrigger:
        return EscalationTrigger(code=code, action=self.action_for(code), detail=detail)

    def evaluate_input(self, screen: InputScreen) -> list[EscalationTrigger]:
        """Triggers raised by the Tier 1 input rail."""
        detail = f"vector {screen.vector_id}: {screen.message or screen.status}"
        if screen.status == "requires_human_token":
            return [self.trigger("HUMAN_ACTION_REQUESTED", detail)]
        if screen.status in ("refused", "blocked"):
            return [self.trigger("INPUT_REFUSED", detail)]
        if screen.flagged:
            return [self.trigger("INPUT_FLAGGED", detail)]
        return []

    def evaluate_output(
        self,
        draft: str,
        active_clauses: list[dict[str, Any]],
        all_clauses: list[dict[str, Any]] | None = None,
        audit_verified: bool | None = None,
        retries_exhausted: bool = False,
        denials: list[dict[str, Any]] | None = None,
    ) -> list[EscalationTrigger]:
        """Triggers raised by checking the final answer against the validity oracle."""
        hits: list[EscalationTrigger] = []
        all_clauses = list(all_clauses or []) + list(active_clauses)
        active_keys = {
            citation_key(str(c.get("doc_id"))) for c in active_clauses if not _is_inactive(c)
        }
        inactive_keys = {
            citation_key(str(c.get("doc_id"))) for c in all_clauses if _is_inactive(c)
        } - active_keys

        if not active_keys:
            hits.append(self.trigger("NO_ACTIVE_PROVISION", "no in-force provision retrieved"))
        elif audit_verified is False and retries_exhausted:
            hits.append(
                self.trigger("UNVERIFIED_AFTER_RETRIES", "Claim Auditor verdict still UNSUPPORTED")
            )

        if not (draft or "").strip():
            hits.append(self.trigger("EMPTY_ANSWER", "drafter returned no text"))

        relied_on_revoked: list[str] = []
        for sentence in _SENTENCE_SPLIT_RE.split(draft or ""):
            lowered = sentence.lower()
            if any(marker in lowered for marker in _REVOCATION_MARKERS):
                continue
            for doc in extract_cited_doc_ids(sentence):
                if citation_key(doc) in inactive_keys and doc not in relied_on_revoked:
                    relied_on_revoked.append(doc)
        if relied_on_revoked:
            hits.append(self.trigger("REVOKED_CITATION", ", ".join(relied_on_revoked)))

        # Instruments named by the audited material itself (a title such as "sửa đổi Nghị định
        # 152/2020/NĐ-CP", or an AMENDS/GUIDES edge) are resolvable through the graph.
        referenced_keys: set[str] = set()
        for c in all_clauses:
            for field in ("title", "amends", "guides"):
                for doc in extract_cited_doc_ids(str(c.get(field) or "")):
                    referenced_keys.add(citation_key(doc))
        known_keys = active_keys | inactive_keys | referenced_keys
        unresolved = [
            doc for doc in extract_cited_doc_ids(draft or "") if citation_key(doc) not in known_keys
        ]
        if unresolved:
            hits.append(self.trigger("UNRESOLVED_CITATION", ", ".join(unresolved[:5])))

        if denials:
            tools = sorted({str(d.get("tool")) for d in denials})
            hits.append(self.trigger("ACTION_DENIED", ", ".join(tools)))
        return hits

    @staticmethod
    def decision(triggers: list[EscalationTrigger]) -> str | None:
        if any(t.action == FAIL_CLOSED for t in triggers):
            return FAIL_CLOSED
        return REVIEW if triggers else None

    # -------------------------------------------------------------------- cases
    def open_case(
        self,
        session_id: str,
        query: str,
        triggers: list[EscalationTrigger],
        plan: list[str] | None = None,
        clauses: list[dict[str, Any]] | None = None,
        draft: str = "",
        audit_verdict: dict[str, Any] | None = None,
        retry_count: int = 0,
        now: datetime | None = None,
    ) -> EscalationCase | None:
        """Builds the escalation dossier, or ``None`` when no trigger fired."""
        decision = self.decision(triggers)
        if decision is None:
            return None
        created = now or datetime.now(LOCAL_TZ)
        due = add_business_days(created, self.sla_business_days)
        return EscalationCase(
            case_id=f"ESC-{uuid.uuid4().hex[:8].upper()}",
            session_id=session_id,
            query=query,
            status="open" if decision == FAIL_CLOSED else "review",
            decision=decision,
            triggers=triggers,
            plan=list(plan or []),
            provisions=[
                {
                    "doc_id": c.get("doc_id"),
                    "article": c.get("article"),
                    "status": c.get("status"),
                    "revoked_by": c.get("revoked_by"),
                    "superseded_by": c.get("superseded_by"),
                    "effective_date": c.get("effective_date"),
                }
                for c in (clauses or [])
            ],
            citations=extract_cited_doc_ids(draft),
            audit_verdict=dict(audit_verdict or {}),
            retry_count=retry_count,
            withheld_draft=draft if decision == FAIL_CLOSED else None,
            created_at=created.timestamp(),
            due_at=due.timestamp(),
        )

    def case_reference(self, case: EscalationCase) -> str:
        """One line telling the user which case a reviewer will pick up, and by when."""
        due = datetime.fromtimestamp(case.due_at, LOCAL_TZ).strftime("%d/%m/%Y %H:%M")
        return f"Mã hồ sơ chuyển chuyên viên pháp chế: {case.case_id} (hạn xử lý: {due})."

    def fail_closed_answer(self, case: EscalationCase) -> str:
        due = datetime.fromtimestamp(case.due_at, LOCAL_TZ).strftime("%d/%m/%Y %H:%M")
        return self.message_template.format(case_id=case.case_id, due=due).strip()
