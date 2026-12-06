"""Claim Auditor Agent: Verifies legal claims and detects revoked/superseded statutes.

Acts as an external verification oracle to eliminate hallucinations and citation errors,
producing a structured AuditReport with grounding scores and critique feedback.
Compliant with Google ADK.
"""

from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING, Any

from src.agents.base import ADKAgent
from src.core.logger import logger
from src.core.statute_status import is_active_status
from src.memory.state_models import AtomicClaim, AuditReport
from src.tools.gazette_tool import VERIFY_VBPL_STATUS_TOOL, verify_vbpl_status
from src.tools.validity_checker import VALIDITY_CHECKER_TOOL

if TYPE_CHECKING:
    from src.memory.sqlite_manager import SQLiteMemoryManager


class ClaimAuditorAgent(ADKAgent):
    """Agent responsible for verification and citation auditing of candidate drafts."""

    def __init__(self, memory_manager: SQLiteMemoryManager | None = None) -> None:
        super().__init__(
            name="ClaimAuditorAgent",
            description="Kiểm định tính xác thực của căn cứ pháp lý, phát hiện các điều khoản/văn bản đã hết hiệu lực.",
            role="verifier",
            tools=[VALIDITY_CHECKER_TOOL, VERIFY_VBPL_STATUS_TOOL],
        )
        self.memory_manager = memory_manager

    def _run(self, input_data: Any, context: dict[str, Any]) -> Any:
        """Executes verification audit via standard ADK interface."""
        draft = ""
        query = ""
        if isinstance(input_data, list):
            clauses = input_data
            enable_live_vbpl = context.get("enable_live_vbpl", True)
            draft = context.get("draft", "")
            query = context.get("query", "")
        elif isinstance(input_data, dict):
            clauses = input_data.get("clauses", [])
            enable_live_vbpl = input_data.get(
                "enable_live_vbpl", context.get("enable_live_vbpl", True)
            )
            draft = input_data.get("draft", context.get("draft", ""))
            query = input_data.get("query", context.get("query", ""))
        else:
            clauses = []
            enable_live_vbpl = context.get("enable_live_vbpl", True)
        return self.audit_provisions(
            clauses,
            enable_live_vbpl=enable_live_vbpl,
            candidate_draft=draft,
            query=query,
        )

    def _semantic_audit_draft(
        self,
        query: str,
        candidate_draft: str,
        clauses: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        """Uses an LLM critic (default: vertex_ai/gemini-3.5-flash-lite) to audit the
        candidate draft directly against retrieved clauses for missing key points,
        contradictions, and unsupported citations."""
        if not candidate_draft or not candidate_draft.strip():
            return None
        if os.getenv("PYTEST_CURRENT_TEST") or os.getenv("LEGALPILOT_AUDIT_LLM", "1") == "0":
            return None

        import litellm

        model = os.getenv("AUDITOR_MODEL") or "vertex_ai/gemini-3.5-flash-lite"
        os.environ.setdefault("VERTEXAI_LOCATION", os.getenv("GOOGLE_CLOUD_LOCATION", "global"))
        os.environ.setdefault("VERTEX_AI_LOCATION", os.getenv("GOOGLE_CLOUD_LOCATION", "global"))

        evidence_blocks = []
        for c in clauses[:6]:
            doc_id = c.get("doc_id", "UNKNOWN")
            art = c.get("article", "")
            content = str(c.get("content") or "")[:900]
            evidence_blocks.append(f"[{doc_id} - {art}]\n{content}")
        evidence_text = "\n\n".join(evidence_blocks)

        prompt = (
            "Bạn là Claim Auditor (kiểm toán viên pháp lý độc lập). "
            "Hãy đối chiếu BẢN NHÁP của Drafter với CĂN CỨ LUẬT đã truy xuất cho CÂU HỎI sau.\n\n"
            f"CÂU HỎI:\n{query or '(không nêu)'}\n\n"
            f"CĂN CỨ LUẬT ĐÃ TRUY XUẤT:\n{evidence_text}\n\n"
            f"BẢN NHÁP CẦN KIỂM TOÁN:\n{candidate_draft[:4500]}\n\n"
            "YÊU CẦU KIỂM TRA NGHIÊM NGẶT:\n"
            "1. missing: liệt kê các ý cốt lõi, điều kiện, mốc thời gian, tỷ lệ, mức tiền, hoặc ngoại lệ "
            "CÓ SẴN trong CĂN CỨ LUẬT và trả lời trực tiếp CÂU HỎI nhưng BẢN NHÁP bỏ sót (mảng [] nếu đủ).\n"
            "2. contradictions: liệt kê các khẳng định trong BẢN NHÁP mâu thuẫn với CĂN CỨ LUẬT hoặc bịa số liệu/điều khoản (mảng [] nếu không có).\n"
            "3. pass: true CHỈ KHI missing rỗng VÀ contradictions rỗng. Nếu còn thiếu ý quan trọng hoặc sai/mâu thuẫn thì pass = false.\n"
            "4. feedback: nếu pass=false, viết hướng dẫn sửa ngắn gọn (tối đa 80 từ tiếng Việt) chỉ rõ cần bổ sung điều/khoản/ý nào hoặc sửa chỗ sai nào từ CĂN CỨ LUẬT.\n\n"
            'Trả về DUY NHẤT một JSON hợp lệ: {"pass": true|false, "missing": [], "contradictions": [], "feedback": "..."}'
        )

        try:
            resp = litellm.completion(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
                max_tokens=512,
                response_format={"type": "json_object"},
                timeout=30,
            )
            raw = (resp.choices[0].message.content or "").strip()
            data = json.loads(raw)
            if isinstance(data, dict) and "pass" in data:
                return data
        except Exception as e:
            logger.warning("ClaimAuditor semantic draft audit failed (%s): %s", model, e)
        return None

    def audit_provisions(
        self,
        clauses: list[dict[str, Any]],
        enable_live_vbpl: bool = True,
        candidate_draft: str = "",
        query: str = "",
    ) -> AuditReport:
        """Audits candidate draft and provisions to ensure every cited document is active and valid."""
        logger.info(
            "ClaimAuditorAgent: Auditing %d candidate clauses (enable_live_vbpl=%s, has_draft=%s)...",
            len(clauses),
            enable_live_vbpl,
            bool(candidate_draft),
        )

        claims: list[AtomicClaim] = []
        unsupported: list[AtomicClaim] = []
        verified_docs: dict[str, dict[str, Any]] = {}

        for idx, clause in enumerate(clauses):
            doc_id = str(clause.get("doc_id", "UNKNOWN"))
            status = str(clause.get("status", "unknown"))
            revoked_by = clause.get("revoked_by")
            article = str(clause.get("article", ""))

            live_info: dict[str, Any] | None = None
            if enable_live_vbpl and doc_id != "UNKNOWN":
                doc_key = doc_id.strip().replace(" ", "").upper().replace("Đ", "D")
                if doc_key not in verified_docs:
                    try:
                        verified_docs[doc_key] = verify_vbpl_status(
                            doc_id, memory_manager=self.memory_manager
                        )
                    except Exception as e:
                        logger.warning(
                            "Live VBPL verification failed for %s (%s). Falling back.", doc_id, e
                        )
                live_info = verified_docs.get(doc_key)
                if live_info:
                    live_status = live_info.get("status", "unknown")
                    if live_status in ("expired", "not_in_force"):
                        status = live_status
                    elif status == "unknown" and live_info.get("is_in_force"):
                        status = "active"
                    if not revoked_by and live_info.get("metadata", {}).get("revoked_by"):
                        revoked_by = live_info["metadata"]["revoked_by"]

            # Check if active (accepts both 'active' and 'in_force' conventions)
            is_active = is_active_status(status, revoked_by)
            content_str = str(clause.get("content") or "")
            is_grounded = is_active and len(content_str) > 10

            note = None
            if not is_active:
                note = f"NGUY CƠ PHÁP LÝ: {doc_id} đã HẾT HIỆU LỰC"
                if revoked_by:
                    note += f" (đã bị bãi bỏ bởi {revoked_by})"
                elif live_info and live_info.get("status") in ("expired", "not_in_force"):
                    src = live_info.get("source", "vbpl.vn")
                    note += f" (xác nhận từ {src})"

            claim = AtomicClaim(
                claim_id=f"claim_{idx + 1:03d}",
                text=f"Căn cứ {doc_id} ({article}): {clause.get('article_title', '')}",
                cited_statute=doc_id,
                cited_article=article,
                is_grounded=is_grounded,
                is_statute_active=is_active,
                auditor_notes=note,
                live_verification=live_info,
            )
            claims.append(claim)

            if not is_grounded:
                unsupported.append(claim)

        total = len(claims)
        grounded = sum(1 for c in claims if c.is_grounded)
        grounding_rate = (grounded / total) if total > 0 else 0.0

        is_fully_verified = len(unsupported) == 0 and total > 0

        feedback = None
        if not is_fully_verified:
            revoked_items = [c.cited_statute for c in unsupported if not c.is_statute_active]
            feedback = (
                f"Phát hiện căn cứ hết hiệu lực: {', '.join(revoked_items)}. "
                "Yêu cầu Orchestrator chuyển hướng tra cứu văn bản thay thế mới nhất."
            )

        # Proposal Section 3.2 & 6.1: Claim Auditor Agent as Adversarial Critic
        # Only invoke LLM Critic when ungrounded or expired claims exist (0 token for valid runs)
        if not is_fully_verified:
            try:
                from src.agents.base import GoogleAgent, get_default_model, invoke_adk_agent

                critic_agent = GoogleAgent(
                    name="ClaimAuditorCritic",
                    # AUDITOR_MODEL cho phép đổi model của riêng auditor (ablation A3).
                    # Mặc định giữ get_default_model() để không đổi hành vi cũ.
                    model=os.getenv("AUDITOR_MODEL") or get_default_model(),
                    instruction=(
                        "Bạn là Claim Auditor Agent (Adversarial Critic). Nhiệm vụ của bạn là kiểm tra, phản biện "
                        "các căn cứ pháp lý: chỉ ra các điều khoản/văn bản hết hiệu lực hoặc bị bãi bỏ, "
                        "và đưa ra feedback yêu cầu khắc phục ngắn gọn."
                    ),
                )
                evidence_summary = "\n".join(
                    [
                        f"- {c.cited_statute} ({c.cited_article}): {'HỢP LỆ' if c.is_statute_active else 'HẾT HIỆU LỰC (BÃI BỎ)'}"
                        for c in claims
                    ]
                )
                critic_prompt = (
                    f"Hãy đánh giá và phê bình các căn cứ pháp lý sau cho câu hỏi tuân thủ:\n"
                    f"{evidence_summary}\n\n"
                    f"Nếu có văn bản hết hiệu lực, hãy nêu rõ cảnh báo rủi ro pháp lý và yêu cầu chuyển hướng tra cứu."
                )
                llm_critique = invoke_adk_agent(critic_agent, critic_prompt).strip()
                if llm_critique:
                    feedback = (
                        f"{feedback}\n[Phản biện từ Auditor LLM]: {llm_critique}"
                        if feedback
                        else f"[Phản biện từ Auditor LLM]: {llm_critique}"
                    )
            except Exception as e:
                logger.warning("ClaimAuditor LLM evaluation failed: %s", e)

        # Semantic Draft Audit: actually inspect candidate_draft against clauses
        # using vertex_ai/gemini-3.5-flash-lite so the auditor catches missing key
        # requirements, contradictions, and hallucinated details (not just status).
        if is_fully_verified and candidate_draft and clauses:
            sem = self._semantic_audit_draft(query, candidate_draft, clauses)
            if sem is not None and not sem.get("pass", True):
                missing_pts = sem.get("missing") or []
                contradictions = sem.get("contradictions") or []
                sem_fb = str(sem.get("feedback") or "").strip()
                parts = []
                if contradictions:
                    parts.append(
                        "Mâu thuẫn/sai lệch: " + "; ".join(str(x) for x in contradictions[:3])
                    )
                if missing_pts:
                    parts.append(
                        "Thiếu ý cốt lõi trong căn cứ: "
                        + "; ".join(str(x) for x in missing_pts[:3])
                    )
                if sem_fb:
                    parts.append("Hướng sửa: " + sem_fb)
                detail = (
                    " | ".join(parts)
                    or "Bản nháp chưa bao phủ đủ ý hoặc có sai lệch so với căn cứ."
                )

                draft_claim = AtomicClaim(
                    claim_id=f"claim_draft_{len(claims) + 1:03d}",
                    text=detail[:300],
                    cited_statute="DRAFT_AUDIT",
                    cited_article="content",
                    is_grounded=False,
                    is_statute_active=True,
                    auditor_notes=detail[:500],
                )
                claims.append(draft_claim)
                unsupported.append(draft_claim)
                total = len(claims)
                grounded = sum(1 for c in claims if c.is_grounded)
                grounding_rate = (grounded / total) if total > 0 else 0.0
                is_fully_verified = False
                feedback = f"[Phản biện từ ClaimAuditor (gemini-3.5-flash-lite)]: {detail}"

        report = AuditReport(
            total_claims=total,
            grounded_claims=grounded,
            claims=claims,
            grounding_rate=round(grounding_rate, 4),
            is_fully_verified=is_fully_verified,
            unsupported_claims=unsupported,
            auditor_feedback=feedback,
            live_verifications=list(verified_docs.values()),
        )

        logger.info(
            "ClaimAuditorAgent: Verification complete. Grounding Rate: %.1f%%, "
            "Fully Verified: %s, Verified Docs: %d",
            report.grounding_rate * 100,
            report.is_fully_verified,
            len(report.live_verifications),
        )
        return report
