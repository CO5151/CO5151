#!/usr/bin/env python3
"""Chấm 600 câu trả lời của 6 run bằng gemini-3.8-flash (Vertex), đúng rubric D2.

Dùng lại nguyên văn JUDGE_PROMPT của scripts/run_gemini_judge_and_export_excel.py
để con số so sánh được với mốc D2 (85%) và paper (91%).

    python scripts/judge_runs.py --config c1 --run-id 1 --workers 8
    python scripts/judge_runs.py --aggregate
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from google import genai  # noqa: E402
from google.genai import types  # noqa: E402
import litellm  # noqa: E402

JUDGE_MODEL = os.getenv("GEMINI_JUDGE_MODEL") or "gemini-3.8-flash"
PROJECT_ID = os.getenv("GOOGLE_CLOUD_PROJECT")
LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION", "global")
RAW = ROOT / "eval" / "raw" / "end_to_end"
TRACES = ROOT / "eval" / "traces"
OUT = ROOT / "eval" / "raw" / "judge"
TESTSET = ROOT / "data" / "benchmarks" / "sbv_testset_tvpl.json"

# --- prompt: copy nguyên văn từ scripts/run_gemini_judge_and_export_excel.py ---
JUDGE_PROMPT_TEMPLATE = """Bạn là giám khảo chấm câu trả lời pháp lý Việt Nam theo chuẩn học thuật nghiêm ngặt.

CÂU HỎI:
{question}

ĐÁP ÁN CHUẨN (do chuyên gia biên soạn, dùng làm mốc đánh giá duy nhất):
{reference}

CĂN CỨ ĐÚNG (số hiệu văn bản_Điều):
{articles}

CÂU TRẢ LỜI CỦA HỆ THỐNG CẦN CHẤM:
{candidate}

HƯỚNG DẪN CHẤM CHI TIẾT:
1. "correct":
   - "correct": nêu đầy đủ ý cốt lõi của đáp án chuẩn, không có nội dung sai lệch bản chất.
   - "partial": nêu được một phần ý cốt lõi, hoặc thiếu ý quan trọng trong đáp án chuẩn.
   - "incorrect": sai lệch bản chất, lạc đề, hoặc không trả lời được.
2. "faithful":
   - true: không có khẳng định nào mâu thuẫn hay trái ngược với đáp án chuẩn/căn cứ luật, không bịa đặt số hiệu luật/con số. Việc chú thích thêm thuật ngữ tương đương hoặc diễn giải bổ sung phù hợp không bị coi là bịa.
   - false: có khẳng định mâu thuẫn trực tiếp với đáp án chuẩn, hoặc bịa số hiệu văn bản/điều khoản không tồn tại.
3. "cites_expected": true nếu trích dẫn đúng số hiệu văn bản và số Điều của căn cứ đúng (chấp nhận cả chữ hoa/thường, ví dụ: 12/2022/TT-NHNN Điều 3).
4. "extra_cites": true nếu có trích dẫn thêm văn bản/điều khoản ngoài danh sách căn cứ đúng (ghi nhận thông tin, không trừ điểm nếu đúng).
5. "conciseness": số nguyên từ 1 đến 5 (5 = súc tích, đi thẳng vào trọng tâm; 1 = dài dòng, lan man).
6. "reason": nhận xét ngắn gọn về câu trả lời (tối đa 30 từ tiếng Việt).
7. "missing": danh sách các ý quan trọng trong đáp án chuẩn mà câu trả lời còn thiếu (mảng rỗng [] nếu không thiếu).
8. "wrong": danh sách các điểm sai hoặc mâu thuẫn (mảng rỗng [] nếu không sai).

Trả về DUY NHẤT một đối tượng JSON với đúng các khóa:
{{"correct": "correct|partial|incorrect", "faithful": true|false, "cites_expected": true|false, "extra_cites": true|false, "conciseness": 1-5, "reason": "...", "missing": [], "wrong": []}}
"""



STRICT_JUDGE_PROMPT_TEMPLATE = """Bạn là giám khảo chấm bài kiểm tra pháp lý ngân hàng Việt Nam cực kỳ khắt khe.
Không cho điểm dễ dãi. Mọi thiếu sót về điều kiện, mốc thời gian, tỷ lệ, mức tiền, đối tượng áp dụng hoặc ngoại lệ đều phải trừ điểm thẳng tay.

CÂU HỎI:
{question}

ĐÁP ÁN CHUẨN (mốc đối chiếu bắt buộc):
{reference}

CĂN CỨ ĐÚNG (số hiệu văn bản_Điều):
{articles}

CÂU TRẢ LỜI CỦA HỆ THỐNG CẦN CHẤM:
{candidate}

HƯỚNG DẪN CHẤM NGHIÊM NGẶT:
1. "correct":
   - "correct": CHỈ KHI nêu ĐẦY ĐỦ 100% các điều kiện, mốc thời gian, tỷ lệ, mức phạt/tiền, đối tượng và ngoại lệ cốt lõi trong ĐÁP ÁN CHUẨN; không sai hoặc mâu thuẫn bất kỳ chi tiết nào.
   - "partial": đúng hướng chính nhưng thiếu ít nhất 1 điều kiện, mốc thời gian, con số hoặc ngoại lệ quan trọng trong đáp án chuẩn.
   - "incorrect": sai bản chất, sai con số/thời hạn, tự suy diễn trái luật, trả lời chung chung né tránh, hoặc lạc đề.
2. "faithful":
   - true: KHÔNG có bất kỳ khẳng định nào mâu thuẫn đáp án chuẩn/luật và KHÔNG bịa số hiệu, điều khoản hay con số.
   - false: có dù chỉ 1 chi tiết sai lệch hoặc bịa đặt.
3. "cites_expected": true CHỈ KHI trích dẫn chính xác số hiệu văn bản VÀ số Điều trong CĂN CỨ ĐÚNG.
4. "score": số nguyên từ 0 đến 10:
   - 9-10: đầy đủ tuyệt đối mọi ý/số liệu/điều khoản (chỉ dành cho "correct" và missing=[]).
   - 6-8: đúng căn cứ và ý chính nhưng thiếu 1-2 chi tiết quan trọng ("partial").
   - 3-5: thiếu nhiều ý cốt lõi hoặc diễn đạt mơ hồ.
   - 0-2: sai bản chất, bịa đặt, hoặc không trả lời được.
5. "missing": liệt kê cụ thể từng ý/số liệu/điều kiện quan trọng còn thiếu (mảng [] nếu không thiếu).
6. "wrong": liệt kê cụ thể từng điểm sai/mâu thuẫn/bịa (mảng [] nếu không có).
7. "reason": giải thích ngắn gọn (tối đa 30 từ tiếng Việt).

Trả về DUY NHẤT một đối tượng JSON với đúng các khóa:
{{"correct": "correct|partial|incorrect", "faithful": true|false, "cites_expected": true|false, "score": 0-10, "reason": "...", "missing": [], "wrong": []}}
"""

def trace_index() -> dict[tuple[str, str, int], dict]:
    """(cfg, run, task_id) -> trace payload."""
    idx = {}
    for f in TRACES.glob("*.json"):
        m = re.match(r"^(c1_audit|c1|c2|c3)_(\d+)_(\d+)_[0-9a-f]+$", f.stem)
        if not m:
            continue
        cfg, run, task = m.group(1), m.group(2), m.group(3)
        try:
            idx[(cfg, run, int(task))] = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
    return idx


def judge_one(client, item: dict, prompt: str, retries: int = 3) -> dict:
    for attempt in range(retries):
        try:
            r = client.models.generate_content(
                model=JUDGE_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.0,
                    max_output_tokens=800,
                    thinking_config=types.ThinkingConfig(thinking_budget=0),
                ),
            )
            verdict = json.loads(r.text)
            u = r.usage_metadata
            return {
                "verdict": verdict,
                "judge_model": JUDGE_MODEL,
                "judge_tokens_in": getattr(u, "prompt_token_count", 0),
                "judge_tokens_out": getattr(u, "candidates_token_count", 0),
            }
        except Exception as exc:  # noqa: BLE001
            if attempt == retries - 1:
                return {"verdict": {}, "error": f"{type(exc).__name__}: {str(exc)[:200]}",
                        "judge_model": JUDGE_MODEL}
            time.sleep(1.5 * (attempt + 1))
    return {"verdict": {}, "error": "unreachable"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", choices=["c1", "c1_audit", "c2", "c3"])
    ap.add_argument("--strict", action="store_true", help="dùng rubric chấm khắt khe + thang 0-10")
    ap.add_argument("--run-id")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--aggregate", action="store_true")
    args = ap.parse_args()

    if args.aggregate:
        return aggregate(strict=args.strict)

    raw = RAW / f"{args.config}_r{args.run_id}.jsonl"
    if not raw.exists():
        raw = RAW / f"{args.config}_sbv_testset_tvpl_r{args.run_id}.jsonl"
    if not raw.exists():
        print("không có", raw); return 1
    qs = {q["question_id"]: q for q in json.loads(TESTSET.read_text(encoding="utf-8"))}
    traces = trace_index()
    rows = [json.loads(l) for l in raw.read_text(encoding="utf-8").splitlines() if l.strip()]

    client = genai.Client(vertexai=True, project=PROJECT_ID, location=LOCATION)
    out_dir = (ROOT / "eval" / "raw" / "judge_strict") if args.strict else OUT
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / f"{args.config}_r{args.run_id}.jsonl"
    tpl = STRICT_JUDGE_PROMPT_TEMPLATE if args.strict else JUDGE_PROMPT_TEMPLATE
    print(f"[judge {args.config} r{args.run_id}] {len(rows)} câu · model={JUDGE_MODEL} · {args.workers} luồng")

    lock = threading.Lock()
    done = 0
    t0 = time.time()

    def work(row):
        tid = row["task_id"]
        q = qs.get(tid) or {}
        tr = traces.get((args.config, args.run_id, tid)) or {}
        prompt = tpl.format(
            question=tr.get("query") or q.get("question", ""),
            reference=q.get("reference_answer", ""),
            articles=", ".join(q.get("relevant_articles", [])),
            candidate=(tr.get("answer") or "(Không có câu trả lời)")[:6000],
        )
        res = judge_one(client, row, prompt)
        return {"task_id": tid, "config": args.config, "run_id": args.run_id,
                "question": (tr.get("query") or "")[:200], **res}

    with dest.open("w", encoding="utf-8") as fh, ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = [pool.submit(work, r) for r in rows]
        for fut in as_completed(futs):
            out = fut.result()
            with lock:
                fh.write(json.dumps(out, ensure_ascii=False) + "\n")
                fh.flush()
                done += 1
                if done % 25 == 0:
                    print(f"  {done}/{len(rows)} ({time.time()-t0:.0f}s)")

    recs = [json.loads(l) for l in dest.read_text(encoding="utf-8").splitlines() if l.strip()]
    ok = sum(1 for r in recs if r["verdict"].get("correct") == "correct")
    err = sum(1 for r in recs if r.get("error"))
    print(f"  xong: correct={ok}/{len(recs)} | lỗi judge={err} | {time.time()-t0:.0f}s")
    print("->", dest.relative_to(ROOT))
    return 0


def aggregate(strict: bool = False) -> int:
    import statistics as st

    src_dir = (ROOT / "eval" / "raw" / "judge_strict") if strict else OUT

    def rate(recs, key, val=True):
        v = [r for r in recs if r.get("verdict", {}).get(key) is not None]
        return 100.0 * sum(1 for r in v if r["verdict"].get(key) == val) / len(v) if v else 0.0

    def strict_pass_rate(recs):
        v = [r for r in recs if r.get("verdict")]
        if not v:
            return 0.0
        ok = sum(
            1 for r in v
            if r["verdict"].get("correct") == "correct"
            and r["verdict"].get("faithful") is True
            and r["verdict"].get("cites_expected") is True
            and not (r["verdict"].get("wrong") or [])
            and not (r["verdict"].get("missing") or [])
        )
        return 100.0 * ok / len(v)

    def mean_score(recs):
        vals = [r["verdict"]["score"] for r in recs if isinstance(r.get("verdict", {}).get("score"), (int, float))]
        return st.mean(vals) if vals else 0.0

    per_run = {}
    for f in sorted(src_dir.glob("*.jsonl")):
        cfg, rid = f.stem.rsplit("_r", 1)
        recs = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
        if not recs:
            continue
        per_run[(cfg, rid)] = {
            "n": len(recs),
            "correct": rate(recs, "correct", "correct"),
            "partial": rate(recs, "correct", "partial"),
            "incorrect": rate(recs, "correct", "incorrect"),
            "faithful": rate(recs, "faithful", True),
            "cites": rate(recs, "cites_expected", True),
            "strict_pass": strict_pass_rate(recs),
            "score": mean_score(recs),
        }

    cfgs = sorted({c for (c, _) in per_run})

    def agg(cfg, key):
        vals = [s[key] for (c, _), s in per_run.items() if c == cfg]
        return (st.mean(vals), st.stdev(vals) if len(vals) > 1 else 0.0) if vals else (0.0, 0.0)

    hdr = f"| Chỉ số (judge {JUDGE_MODEL}{' STRICT' if strict else ''}) | " + " | ".join(cfgs) + " |"
    sep = "|---|" + "|".join(["---:"] * len(cfgs)) + "|"
    lines = [hdr, sep]
    metrics = [
        ("strict_pass", "Strict Pass (100% đủ + không thiếu/sai)", "%"),
        ("correct", "Correct (đầy đủ ý)", "%"),
        ("partial", "Partial", "%"),
        ("incorrect", "Incorrect", "%"),
        ("faithful", "Faithful", "%"),
        ("cites", "Cites expected", "%"),
    ]
    if strict:
        metrics.insert(0, ("score", "Điểm trung bình (0-10)", ""))
    for key, label, unit in metrics:
        cells = []
        for c in cfgs:
            m, sd = agg(c, key)
            cells.append(f"{m:.2f} ± {sd:.2f}{unit}" if key == "score" else f"{m:.1f} ± {sd:.1f}{unit}")
        lines.append(f"| {label} | " + " | ".join(cells) + " |")

    body = "\n".join(lines)
    out_md = ROOT / "eval" / ("judge_strict_summary.md" if strict else "judge_summary.md")
    out_md.write_text(body + "\n", encoding="utf-8")
    print(body)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
