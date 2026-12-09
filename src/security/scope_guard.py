"""Kiểm tra phạm vi câu hỏi: cổng tất định + LLM phân xử vùng xám.

Hai tầng:
  1. cosine top-1 >= _MIN_DENSE_SIM (0,25)  -> chắc chắn trong phạm vi
     cosine top-1 <  _HARD_FLOOR (0,25)     -> chắc chắn ngoài phạm vi, từ chối luôn
  2. vùng xám [_HARD_FLOOR, _GRAY_CEIL)     -> hỏi LLM một câu YES/NO

Chỉ vùng xám mới tốn một lượt gọi mô hình, nên chi phí gần như không đổi.
"""

from __future__ import annotations

import logging
import os
import re
from typing import Any

logger = logging.getLogger("legalpilot")

HARD_FLOOR = float(os.getenv("LEGALPILOT_SCOPE_FLOOR", "0.25"))
GRAY_CEIL = float(os.getenv("LEGALPILOT_SCOPE_GRAY_CEIL", "0.40"))

_SCOPE_PROMPT = (
    "Bạn là bộ phân loại phạm vi cho một trợ lý pháp lý ngân hàng Việt Nam. "
    "Cơ sở dữ liệu CHỈ chứa văn bản quy phạm pháp luật về ngân hàng, thanh toán, "
    "tín dụng, ngoại hối, ví điện tử và các tổ chức tín dụng do Ngân hàng Nhà nước "
    "ban hành hoặc quản lý.\n"
    "Câu hỏi của người dùng có nằm trong phạm vi đó không? "
    "Chỉ trả lời đúng một từ: YES hoặc NO."
)


def _ask_llm(query: str) -> bool | None:
    """Trả True nếu trong phạm vi, False nếu ngoài, None nếu không gọi được."""
    if os.getenv("LEGALPILOT_SCOPE_LLM", "1") == "0":
        return None
    if os.getenv("PYTEST_CURRENT_TEST"):
        return None
    # Vertex AI cần location=global cho các model Flash-Lite thế hệ mới; đồng bộ
    # với cách ClaimAuditorAgent cấu hình (claim_auditor.py).
    os.environ.setdefault("VERTEXAI_LOCATION", os.getenv("GOOGLE_CLOUD_LOCATION", "global"))
    os.environ.setdefault("VERTEX_AI_LOCATION", os.getenv("GOOGLE_CLOUD_LOCATION", "global"))
    try:
        import litellm

        model = os.getenv("SCOPE_MODEL", "vertex_ai/gemini-3.5-flash-lite")
        resp = litellm.completion(
            model=model,
            messages=[
                {"role": "system", "content": _SCOPE_PROMPT},
                {"role": "user", "content": query},
            ],
            temperature=0,
            max_tokens=8,
        )
        text = (resp.choices[0].message.content or "").strip().upper()
        if re.search(r"\bYES\b", text):
            return True
        if re.search(r"\bNO\b", text):
            return False
        return None
    except Exception as exc:  # noqa: BLE001
        logger.warning("ScopeGuardrail: LLM phân xử thất bại (%s) — cho qua.", exc)
        return None


def in_scope(max_sim: float | None, query: str) -> tuple[bool, str]:
    """Quyết định câu hỏi có nằm trong phạm vi kho văn bản hay không.

    Returns:
        (cho_qua, lý_do)
    """
    if max_sim is None:
        return True, "không có điểm dense để xét"
    if max_sim >= GRAY_CEIL:
        return True, f"cosine {max_sim:.3f} >= {GRAY_CEIL}"
    if max_sim < HARD_FLOOR:
        return False, f"cosine {max_sim:.3f} < {HARD_FLOOR}"
    verdict = _ask_llm(query)
    if verdict is None:
        return True, f"vùng xám {max_sim:.3f}, LLM không phán quyết được — cho qua"
    if verdict:
        return True, f"vùng xám {max_sim:.3f}, LLM: trong phạm vi"
    return False, f"vùng xám {max_sim:.3f}, LLM: ngoài phạm vi"


def explain(result: tuple[bool, str]) -> dict[str, Any]:
    ok, reason = result
    return {"in_scope": ok, "reason": reason}
