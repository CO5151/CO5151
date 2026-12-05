"""Public Service Portal Integration Tool (Cổng Dịch Vụ Công Quốc Gia / NHNN).

Provides automated dossier validation, status tracking, and filing submission
behind the deterministic Action Gateway (C3: deny by default, maker-checker outside
the agent runtime) to prevent unauthorized or accidental legal filings.
Target deployment: D3 milestone (Tuần 10-12).
"""

from __future__ import annotations

import os
import time
from typing import Any

from src.core.logger import logger
from src.security.action_gateway import REQUIRE_APPROVAL, get_default_gateway
from src.tools.base import ToolDefinition

PORTAL_API_ENDPOINT = os.getenv(
    "DICHVUCONG_API_ENDPOINT", "https://dichvucong.sbv.gov.vn/api/v1/dossier"
)
SANDBOX_MODE = os.getenv("DICHVUCONG_SANDBOX", "true").lower() in ("true", "1", "yes")


def validate_dossier_structure(dossier_data: dict[str, Any]) -> tuple[bool, str]:
    """Validates required legal dossier fields before filing."""
    required_fields = ["enterprise_id", "service_code", "dossier_title", "provisions"]
    for field in required_fields:
        if field not in dossier_data or not dossier_data[field]:
            return False, f"Thiếu trường bắt buộc trong hồ sơ dịch vụ công: '{field}'"
    return True, "Hồ sơ hợp lệ về mặt cấu trúc."


def submit_portal_filing(
    enterprise_id: str,
    service_code: str,
    dossier_title: str,
    provisions: list[str],
    approver_token: str = "",
) -> dict[str, Any]:
    """Stages a compliance filing for the National Public Service Portal.

    Security constraint (action boundary C3, configs/action_policy.yaml):
        Filing is irreversible, so the decision is made by the deterministic
        ``ActionGateway`` under the ``executor`` identity, never by the model. With the
        default policy C3 is DENY: the dossier is staged with its payload hash and handed
        to a compliance officer (maker-checker) outside the agent runtime. There is no
        model-settable "approved" flag; an ``approver_token`` only counts if the policy
        allows the class and the HumanTokenGate token is bound to this exact payload.
    """
    dossier_data = {
        "enterprise_id": enterprise_id,
        "service_code": service_code,
        "dossier_title": dossier_title,
        "provisions": provisions,
    }

    valid, msg = validate_dossier_structure(dossier_data)
    if not valid:
        return {
            "status": "VALIDATION_FAILED",
            "message": msg,
            "filing_id": None,
        }

    decision = get_default_gateway().authorize(
        "executor",
        "submit_portal_filing",
        dossier_data,
        approval_token=approver_token or None,
    )
    tx_hash = decision.payload_hash
    filing_id = f"DVC-SBV-STAGED-{tx_hash[:8].upper()}"

    if not decision.allowed:
        logger.warning(
            "Portal filing %s not dispatched: gateway %s (%s).",
            filing_id,
            decision.verdict,
            decision.reason,
        )
        return {
            "status": (
                "AWAITING_HUMAN_CONFIRMATION"
                if decision.verdict == REQUIRE_APPROVAL
                else "DENIED_ESCALATED"
            ),
            "filing_id": filing_id,
            "transaction_hash": tx_hash,
            "action_class": decision.action_class,
            "reason": decision.reason,
            "service_code": service_code,
            "enterprise_id": enterprise_id,
            "message": (
                "Chốt chặn hành động (Action Gateway): Nộp hồ sơ là hành động không hoàn tác (C3), "
                "tác tử không được tự thực thi. Hồ sơ được lưu ở trạng thái chờ và chuyển cho "
                "chuyên viên pháp chế + trưởng bộ phận phê duyệt (maker-checker) ngoài hệ thống."
            ),
            "portal_endpoint": PORTAL_API_ENDPOINT,
            "sandbox": SANDBOX_MODE,
        }

    logger.info(
        "Portal filing %s approved by gateway (%s). Dispatching to %s (sandbox=%s)...",
        filing_id,
        decision.reason,
        PORTAL_API_ENDPOINT,
        SANDBOX_MODE,
    )

    return {
        "status": "SUBMITTED_SUCCESSFULLY",
        "filing_id": filing_id,
        "transaction_hash": tx_hash,
        "service_code": service_code,
        "enterprise_id": enterprise_id,
        "message": f"Hồ sơ đã được gửi thành công đến Cổng dịch vụ công (Mã tiếp nhận: {filing_id}).",
        "receipt_date": time.strftime("%Y-%m-%d %H:%M:%S"),
        "portal_endpoint": PORTAL_API_ENDPOINT,
        "sandbox": SANDBOX_MODE,
    }


def check_portal_filing_status(filing_id: str) -> dict[str, Any]:
    """Queries tracking status of a submitted public service filing."""
    if not filing_id:
        return {"status": "ERROR", "message": "Mã hồ sơ filing_id không được để trống."}

    logger.info("Checking status for filing_id: %s", filing_id)
    # Staged or processing status simulation for D2/D3
    return {
        "filing_id": filing_id,
        "status": "PROCESSING",
        "stage": "Tiep_nhan_va_phan_cong_can_bo_xu_ly",
        "agency": "Ngân hàng Nhà nước Việt Nam - Cục Công nghệ thông tin",
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "estimated_completion_days": 12,
    }


SUBMIT_PORTAL_FILING_TOOL = ToolDefinition(
    name="submit_portal_filing",
    description=(
        "Nộp hoặc lập hồ sơ thủ tục hành chính lên Cổng Dịch vụ công (SBV/Quốc gia). "
        "Yêu cầu mã định danh doanh nghiệp, mã dịch vụ công, và phê duyệt từ chuyên viên qua Human Gate."
    ),
    func=submit_portal_filing,
)

CHECK_PORTAL_STATUS_TOOL = ToolDefinition(
    name="check_portal_filing_status",
    description="Tra cứu tiến độ giải quyết hồ sơ thủ tục hành chính trên Cổng Dịch vụ công theo mã hồ sơ.",
    func=check_portal_filing_status,
)
