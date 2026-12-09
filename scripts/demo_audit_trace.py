#!/usr/bin/env python3
"""In rõ vòng Drafter -> ClaimAuditor -> answer_gate cho MỘT câu hỏi.

    python scripts/demo_audit_trace.py            # mặc định câu #4
    python scripts/demo_audit_trace.py --task 3

Dùng để quay video: cho thấy agent system thật sự sửa bài, không chỉ trả lời.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")
os.environ.setdefault("VERTEXAI_LOCATION", os.getenv("GOOGLE_CLOUD_LOCATION", "global"))
os.environ.setdefault("VERTEX_AI_LOCATION", os.getenv("GOOGLE_CLOUD_LOCATION", "global"))
os.environ.setdefault("AUDITOR_MODEL", "vertex_ai/gemini-3.5-flash-lite")
os.environ["LEGALPILOT_ENABLE_CLAIM_AUDITOR"] = "1"

BAR = "=" * 78


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", type=int, default=4, help="question_id trong sbv_testset_tvpl.json")
    args = ap.parse_args()

    testset = json.loads((ROOT / "data/benchmarks/sbv_testset_tvpl.json").read_text(encoding="utf-8"))
    item = next((q for q in testset if q.get("question_id") == args.task), None)
    if item is None:
        print(f"Không tìm thấy question_id={args.task}")
        return 1

    from src.agents.orchestrator import LegalOrchestrator
    from src.memory.state_models import EnterpriseProfile

    profile = EnterpriseProfile(
        company_name="Công ty TNHH Fintech Mẫu",
        entity_type="Doanh nghiệp FDI",
        charter_capital=30_000_000_000.0,
        sector_code="6419",
        headcount=40,
        foreign_ownership_ratio=0.49,
    )

    print(BAR)
    print(f"CÂU HỎI #{args.task}: {item['question']}")
    print(BAR)
    print("Cấu hình: ClaimAuditorAgent BẬT (gemini-3.5-flash-lite) + answer_gate\n")

    t0 = time.time()
    state = LegalOrchestrator().run(
        query=item["question"], enterprise_profile=profile, enable_live_vbpl=False
    )
    elapsed = time.time() - t0

    rep = state.audit_report
    print("── KẾT QUẢ VÒNG KIỂM CHỨNG ─────────────────────────────────────────")
    print(f"  Số lần phải sửa lại bản nháp : {state.retry_count}")
    print(f"  Trạng thái đầu ra            : {state.answer_status}")
    if rep is not None:
        total = getattr(rep, "total_claims", 0)
        grounded = getattr(rep, "grounded_claims", 0)
        rate = getattr(rep, "grounding_rate", 0.0)
        print(f"  Luận điểm / hợp lệ           : {grounded}/{total}  (grounding {rate:.1%})")
        print(f"  Đã kiểm chứng đầy đủ         : {getattr(rep, 'is_fully_verified', False)}")
        feedback = getattr(rep, "auditor_feedback", None) or getattr(rep, "critique_feedback", None)
        if feedback:
            print("\n── PHẢN BIỆN CỦA ClaimAuditorAgent ────────────────────────────────")
            for line in str(feedback).split(";"):
                line = line.strip()
                if line:
                    print(f"  • {line[:160]}")
    print(f"\n  Thời gian: {elapsed:.1f} s")
    print(BAR)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
