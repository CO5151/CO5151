#!/usr/bin/env python3
"""Harness đánh giá end-to-end song song cho A3 (2 cấu hình × nhiều run × 100 câu).

    # C1 (đầy đủ, có Claim Auditor) — 1 run
    python scripts/eval_parallel.py --config c1 --run-id 1 --workers 10

    # C2 (bỏ Claim Auditor) — 1 run
    LEGALPILOT_ENABLE_CLAIM_AUDITOR=0 python scripts/eval_parallel.py --config c2 --run-id 1

    # Đo latency tuần tự (1 request/lúc, không tranh chấp)
    python scripts/eval_parallel.py --config c1 --run-id lat --workers 1

Ghi mỗi task 1 dòng JSONL: run_id, config, task_id, worker, latency_ms,
tokens_in/out, cost_usd, verdict, error_class, trace_path.

Autor: gemini-3.5-flash-lite qua Vertex (thinking tắt) — đặt bằng AUDITOR_MODEL.
"""
from __future__ import annotations

import argparse
import json
import os
import threading
import time
import uuid
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import sys

sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

# Vertex mặc định us-central1 -> 404 với model mới; project này dùng "global".
os.environ.setdefault("VERTEXAI_LOCATION", os.getenv("GOOGLE_CLOUD_LOCATION", "global"))
os.environ.setdefault("VERTEX_AI_LOCATION", os.getenv("GOOGLE_CLOUD_LOCATION", "global"))

import litellm  # noqa: E402
from litellm.integrations.custom_logger import CustomLogger  # noqa: E402

TESTSET = ROOT / "data" / "benchmarks" / "sbv_testset_tvpl.json"
GRAPH_EXPORT = ROOT / "data" / "processed" / "neo4j_graph_export.json"
OUTDIR = ROOT / "eval" / "raw" / "end_to_end"

# Giá USD / 1 token. Nguồn: Vertex AI pricing (gemini-3.5-flash-lite 0.30/2.50 per 1M)
# và litellm.model_cost (deepseek-chat 0.28/0.42 per 1M). Ghi ngày đo vào log.
PRICES = {
    "vertex_ai/gemini-3.5-flash-lite": (0.30e-6, 2.50e-6),
    "gemini-3.5-flash-lite": (0.30e-6, 2.50e-6),
    "deepseek/deepseek-chat": (0.28e-6, 0.42e-6),
    "deepseek-chat": (0.28e-6, 0.42e-6),
}

# ADK chạy LLM trong thread con của chính nó -> không dùng thread-local được.
# Mỗi process xử lý TUẦN TỰ từng câu nên một bucket cấp process là chính xác.
_BUCKET: list[dict] = []
_BUCKET_LOCK = threading.Lock()


def _usage_bucket() -> list[dict]:
    return _BUCKET


class UsageTracker(CustomLogger):
    """Gom token từng lần gọi LLM vào bucket riêng của thread đang chạy."""

    def _record(self, kwargs, response_obj):
        try:
            u = getattr(response_obj, "usage", None)
            if u is None:
                return
            tin = getattr(u, "prompt_tokens", 0) or getattr(u, "input_tokens", 0) or 0
            tout = getattr(u, "completion_tokens", 0) or getattr(u, "output_tokens", 0) or 0
            model = str((kwargs or {}).get("model") or getattr(response_obj, "model", "") or "")
            with _BUCKET_LOCK:
                _BUCKET.append({"model": model, "in": int(tin), "out": int(tout)})
        except Exception:
            pass

    # ADK gọi LiteLLM qua đường async -> phải bắt cả 2 hook.
    def log_success_event(self, kwargs=None, response_obj=None, start_time=None, end_time=None, **kw):
        self._record(kwargs, response_obj)

    async def async_log_success_event(self, kwargs=None, response_obj=None, start_time=None, end_time=None, **kw):
        self._record(kwargs, response_obj)


litellm.callbacks = [UsageTracker()]
litellm.drop_params = True


def cost_of(calls: list[dict]) -> tuple[float, int, int]:
    total = 0.0
    tin = tout = 0
    for c in calls:
        pin, pout = PRICES.get(c["model"], (0.0, 0.0))
        if pin == 0.0:
            e = litellm.model_cost.get(c["model"])
            if e:
                pin, pout = e.get("input_cost_per_token", 0.0), e.get("output_cost_per_token", 0.0)
        total += c["in"] * pin + c["out"] * pout
        tin += c["in"]
        tout += c["out"]
    return total, tin, tout


# ---------------------------------------------------------------- inventory
def load_inventory() -> tuple[set[tuple[str, str]], set[str]]:
    """(cặp (số điều, doc_id) có thật, tập doc_id còn hiệu lực).

    Neo4j có thể tắt -> dựng từ 2 bản export tĩnh (Qdrant chunks + graph export).
    Qdrant cho 91 điều / 103 chunk (khớp con số trong báo cáo).
    """
    from src.core.doc_ids import canonical_doc_id

    pairs: set[tuple[str, str]] = set()
    active: set[str] = set()

    qd = json.loads((ROOT / "data" / "processed" / "qdrant_chunks_export.json").read_text(encoding="utf-8"))
    for c in qd:
        pl = c.get("payload") or {}
        num = str(pl.get("article_number") or "").strip()
        doc = str(pl.get("doc_id") or "").strip()
        if num and doc:
            cid = canonical_doc_id(doc)
            pairs.add((num, cid))
            if str(pl.get("status", "")).lower() in ("in_force", "active", "in-force"):
                active.add(cid)

    try:
        g = json.loads(GRAPH_EXPORT.read_text(encoding="utf-8"))
        import re as _re

        for doc, body in g.items():
            cid = canonical_doc_id(doc)
            if str(body.get("status", "")).lower() in ("in_force", "active", "in-force"):
                active.add(cid)
            for art in body.get("articles") or []:
                m = _re.search(r"(\d+)", str(art.get("article", "")))
                if m:
                    pairs.add((m.group(1), cid))
    except Exception:
        pass
    return pairs, active


def gt_pairs(relevant: list[str]) -> set[tuple[str, str]]:
    import re as _re

    out = set()
    for item in relevant or []:
        m = _re.match(r"(.+)_(\d+)$", str(item).lower().strip())
        if m:
            from src.core.doc_ids import canonical_doc_id

            out.add((m.group(2), canonical_doc_id(m.group(1))))
    return out


# ---------------------------------------------------------------- one task
def run_task(orch, q, pairs, active, run_id, cfg, worker, limit_answer=1500) -> dict:
    from src.security.answer_gate import extract_citations

    _usage_bucket().clear()
    row = {
        "run_id": run_id, "config": cfg, "task_id": q["question_id"], "worker": worker,
        "ts": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
    }
    t0 = time.perf_counter()
    trace_id = f"{cfg}_{run_id}_{q['question_id']}_{uuid.uuid4().hex[:6]}"
    try:
        st = orch.run(q["question"], enable_live_vbpl=False)
        answer = st.final_compliance_dossier or ""
        dt = (time.perf_counter() - t0) * 1000
        cites = extract_citations(answer)
        valid = bool(cites) and all(c in pairs and c[1] in active for c in cites)
        hit = bool(cites & gt_pairs(q.get("relevant_articles", [])))
        cost, tin, tout = cost_of(_usage_bucket())
        row.update({
            "status": st.answer_status,
            "latency_ms": round(dt, 1),
            "has_citation": bool(cites),
            "citations_valid": bool(valid),
            "gt_hit": bool(hit),
            "n_citations": len(cites),
            "retries": getattr(st, "retry_count", 0),
            "tokens_in": tin, "tokens_out": tout, "cost_usd": round(cost, 8),
            "llm_calls": len(_usage_bucket()),
            "answer_chars": len(answer),
            # success proxy theo định nghĩa paper: không abstain + dẫn chiếu hợp lệ + trúng căn cứ
            "abstain": not bool(cites),
            "verdict": "ok" if (bool(cites) and valid and hit) else "fail",
            "trace_path": f"eval/traces/{trace_id}.json",
        })
        (ROOT / "eval" / "traces").mkdir(parents=True, exist_ok=True)
        (ROOT / "eval" / "traces" / f"{trace_id}.json").write_text(
            json.dumps({
                "task_id": q["question_id"], "config": cfg, "run_id": run_id,
                "query": q["question"], "answer": answer,
                "guardrail_verdicts": getattr(st, "guardrail_verdicts", []),
                "audit": getattr(getattr(st, "audit_report", None), "model_dump", lambda: {})(),
                "usage": _usage_bucket(),
            }, ensure_ascii=False, default=str),
            encoding="utf-8",
        )
    except Exception as exc:  # noqa: BLE001 - ghi lỗi, không bỏ câu
        row.update({
            "status": "error", "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            "has_citation": False, "citations_valid": False, "gt_hit": False, "abstain": True,
            "error_class": type(exc).__name__, "error": str(exc)[:400],
            "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0, "llm_calls": 0,
            "verdict": "error",
        })
    return row


# ---------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True, choices=["c1", "c1_audit", "c2", "c3"])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--limit", type=int, default=100)
    ap.add_argument("--start", type=int, default=1)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--out", default="")
    ap.add_argument("--testset", default="", help="đường dẫn testset (mặc định sbv_testset_tvpl.json)")
    args = ap.parse_args()

    os.environ["LEGALPILOT_ENABLE_CLAIM_AUDITOR"] = "1" if args.config in ("c1", "c1_audit", "c3") else "0"
    os.environ["LEGALPILOT_AUDIT_LLM"] = "1" if args.config == "c1_audit" else "0"
    os.environ["LEGALPILOT_DISABLE_CITATION_GATE"] = "1" if args.config == "c3" else "0"
    os.environ.setdefault("AUDITOR_MODEL", "vertex_ai/gemini-3.5-flash-lite")

    from src.agents.orchestrator import LegalOrchestrator

    pairs, active = load_inventory()
    testset = Path(args.testset) if args.testset else TESTSET
    qs = json.loads(testset.read_text(encoding="utf-8"))
    sample = qs[args.start - 1: args.start - 1 + args.limit]
    tag = testset.stem
    print(f"[{args.config} r{args.run_id}] graph={len(pairs)} điều/{len(active)} VB hiệu lực "
          f"| {len(sample)} câu | {args.workers} worker | auditor={os.getenv('AUDITOR_MODEL')}")
    print(f"       claim_auditor={'ON' if os.getenv('LEGALPILOT_ENABLE_CLAIM_AUDITOR') == '1' else 'OFF'}")

    OUTDIR.mkdir(parents=True, exist_ok=True)
    base = Path(args.out) if args.out else OUTDIR / f"{args.config}_{tag}_r{args.run_id}.jsonl"

    # Chia câu thành N khúc, mỗi khúc 1 process xử lý tuần tự -> đếm token chính xác
    n = max(1, args.workers)
    chunks = [sample[i::n] for i in range(n)]
    jobs = [(args.config, args.run_id, ch, i, tag) for i, ch in enumerate(chunks) if ch]

    t_start = time.time()
    parts: list[Path] = []
    with ProcessPoolExecutor(max_workers=len(jobs)) as pool:
        futs = [pool.submit(run_chunk, job) for job in jobs]
        for fut in as_completed(futs):
            part, stats = fut.result()
            parts.append(Path(part))
            print(f"  xong {Path(part).name}: {stats['n']} câu, {stats['sec']:.0f}s, "
                  f"lỗi={stats['errors']}")

    with base.open("w", encoding="utf-8") as out:
        for part in sorted(parts):
            out.write(Path(part).read_text(encoding="utf-8"))
            Path(part).unlink(missing_ok=True)

    rows = [json.loads(l) for l in base.read_text(encoding="utf-8").splitlines() if l.strip()]
    ok = sum(1 for r in rows if r.get("verdict") == "ok")
    cost = sum(r.get("cost_usd", 0) for r in rows)
    lat = sorted(r["latency_ms"] for r in rows)
    print(f"\n[{args.config} r{args.run_id}] n={len(rows)} ok={ok} ({ok/len(rows):.1%}) "
          f"| cost=${cost:.4f} | p50={lat[len(lat)//2]/1000:.1f}s | tổng {time.time()-t_start:.0f}s")
    print(f"-> {base.relative_to(ROOT)}")
    return 0


def run_chunk(job) -> tuple[str, dict]:
    """Chạy 1 khúc câu TUẦN TỰ trong 1 process riêng. Trả (đường dẫn file, thống kê)."""
    cfg, run_id, tasks, idx, tag = job
    os.environ["LEGALPILOT_ENABLE_CLAIM_AUDITOR"] = "1" if cfg in ("c1", "c1_audit", "c3") else "0"
    os.environ["LEGALPILOT_AUDIT_LLM"] = "1" if cfg == "c1_audit" else "0"
    os.environ["LEGALPILOT_DISABLE_CITATION_GATE"] = "1" if cfg == "c3" else "0"
    os.environ.setdefault("AUDITOR_MODEL", "vertex_ai/gemini-3.5-flash-lite")

    from src.agents.orchestrator import LegalOrchestrator

    pairs, active = load_inventory()
    orch = LegalOrchestrator()
    OUTDIR.mkdir(parents=True, exist_ok=True)
    path = OUTDIR / f".{cfg}_{tag}_r{run_id}_w{idx}.jsonl"
    t0 = time.time()
    errors = 0
    with path.open("w", encoding="utf-8") as fh:
        for q in tasks:
            row = run_task(orch, q, pairs, active, run_id, cfg, idx)
            errors += row.get("verdict") == "error"
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            fh.flush()
    return str(path), {"n": len(tasks), "sec": time.time() - t0, "errors": errors}


if __name__ == "__main__":
    raise SystemExit(main())
