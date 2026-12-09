#!/usr/bin/env python3
"""Demo so sánh BẬT vs TẮT Auditor trên cùng câu hỏi -> bảng cuối video.

    python scripts/demo_ab.py

Xuất: eval/demo/ab_summary.json + eval/demo/AB_TABLE.md
"""
from __future__ import annotations

import json
import os
import re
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

import litellm  # noqa: E402
from litellm.integrations.custom_logger import CustomLogger  # noqa: E402

PRICES = {
    "vertex_ai/gemini-3.5-flash-lite": (0.30e-6, 2.50e-6),
    "gemini-3.5-flash-lite": (0.30e-6, 2.50e-6),
    "deepseek/deepseek-chat": (0.28e-6, 0.42e-6),
    "deepseek-chat": (0.28e-6, 0.42e-6),
}
CALLS: list[dict] = []


class Tracker(CustomLogger):
    def _rec(self, kwargs, response_obj):
        u = getattr(response_obj, "usage", None)
        if u is None:
            return
        m = str((kwargs or {}).get("model") or getattr(response_obj, "model", "") or "")
        CALLS.append({"model": m, "in": int(getattr(u, "prompt_tokens", 0) or 0),
                      "out": int(getattr(u, "completion_tokens", 0) or 0)})

    def log_success_event(self, kwargs=None, response_obj=None, start_time=None, end_time=None, **kw):
        self._rec(kwargs, response_obj)

    async def async_log_success_event(self, kwargs=None, response_obj=None, start_time=None, end_time=None, **kw):
        self._rec(kwargs, response_obj)


litellm.callbacks = [Tracker()]
litellm.drop_params = True

CASES = [
    {
        "id": "AB1",
        "query": ("Thời hạn đăng ký khoản vay nước ngoài trung và dài hạn với Ngân hàng Nhà nước là bao lâu?"),
        "must_contain": ["30 ngày"],
        "label": "Thời hạn đăng ký khoản vay nước ngoài (TT 12/2022/TT-NHNN)",
    },
    {
        "id": "AB2",
        "query": ("Điều kiện cấp giấy phép và mức vốn điều lệ tối thiểu để cung cấp dịch vụ ví điện tử là gì?"),
        "must_contain": ["50 tỷ", "tỷ đồng"],
        "label": "Điều kiện cấp phép ví điện tử (NĐ 52/2024/NĐ-CP)",
    },
]


def run(query: str, auditor: bool) -> dict:
    os.environ["LEGALPILOT_ENABLE_CLAIM_AUDITOR"] = "1" if auditor else "0"
    for k in ("src.agents.orchestrator", "src.agents.claim_auditor"):
        sys.modules.pop(k, None)
    from src.agents.orchestrator import LegalOrchestrator
    from src.memory.state_models import EnterpriseProfile
    from src.security.answer_gate import extract_citations

    CALLS.clear()
    orch = LegalOrchestrator()
    profile = EnterpriseProfile(
        company_name="Công ty TNHH Fintech Mẫu", entity_type="Doanh nghiệp FDI",
        charter_capital=30_000_000_000.0, sector_code="6419", headcount=40,
        foreign_ownership_ratio=0.49,
    )
    t0 = time.time()
    state = orch.run(query=query, enterprise_profile=profile, enable_live_vbpl=False)
    dt = time.time() - t0
    ans = state.final_compliance_dossier or ""
    cites = sorted(extract_citations(ans))
    cost = sum(c["in"] * PRICES.get(c["model"], (0, 0))[0] + c["out"] * PRICES.get(c["model"], (0, 0))[1]
               for c in CALLS)
    audit_fb = None
    rep = getattr(state, "audit_report", None)
    if rep is not None:
        audit_fb = getattr(rep, "auditor_feedback", None)
    return {
        "status": state.answer_status, "latency_s": round(dt, 2),
        "n_citations": len(cites), "citations": [f"{d} Điều {a}" for a, d in cites],
        "n_retries": getattr(state, "retry_count", 0),
        "llm_calls": len(CALLS),
        "gemini_calls": sum(1 for c in CALLS if "gemini" in c["model"]),
        "cost_usd": round(cost, 6), "answer_chars": len(ans),
        "answer": ans, "auditor_feedback": audit_fb,
    }


def fact_hit(ans: str, needles: list[str]) -> bool:
    a = ans.lower()
    return any(n.lower() in a for n in needles)


def main() -> int:
    out = ROOT / "eval" / "demo"
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for case in CASES:
        print(f"[{case['id']}] {case['label']}")
        off = run(case["query"], auditor=False)
        print(f"   TẮT  Auditor: {off['status']:12s} {off['latency_s']:5.1f}s "
              f"{off['n_citations']} trích dẫn ${off['cost_usd']:.5f} gemini={off['gemini_calls']}")
        on = run(case["query"], auditor=True)
        print(f"   BẬT  Auditor: {on['status']:12s} {on['latency_s']:5.1f}s "
              f"{on['n_citations']} trích dẫn ${on['cost_usd']:.5f} gemini={on['gemini_calls']}")

        rows.append({
            "id": case["id"], "label": case["label"], "query": case["query"],
            "must_contain": case["must_contain"],
            "off": {k: v for k, v in off.items()},
            "on": {k: v for k, v in on.items()},
            "fact_off": fact_hit(off["answer"], case["must_contain"]),
            "fact_on": fact_hit(on["answer"], case["must_contain"]),
        })
        (out / f"{case['id']}_on.md").write_text(on["answer"], encoding="utf-8")
        (out / f"{case['id']}_off.md").write_text(off["answer"], encoding="utf-8")

    (out / "ab_summary.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = ["| Kịch bản | Auditor | Trạng thái | Trích dẫn | Số lượt sửa | Gemini calls | Latency | Cost | Có chi tiết cốt lõi |",
             "|---|---|---|---:|---:|---:|---:|---:|---|"]
    for r in rows:
        for tag, d, fh in (("TẮT", r["off"], r["fact_off"]), ("BẬT", r["on"], r["fact_on"])):
            lines.append(f"| {r['id']} {r['label']} | **{tag}** | {d['status']} | {d['n_citations']} | "
                         f"{d['n_retries']} | {d['gemini_calls']} | {d['latency_s']} s | "
                         f"${d['cost_usd']:.5f} | {'✅' if fh else '❌'} |")
    table = "\n".join(lines)
    (out / "AB_TABLE.md").write_text(table + "\n", encoding="utf-8")
    print("\n" + table)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
