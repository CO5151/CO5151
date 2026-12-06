"""Phân loại lỗi end-to-end theo nguyên nhân, dùng cho bảng phân tích lỗi của báo cáo D3.

Mỗi task-run được xếp vào đúng một nhóm theo thứ tự ưu tiên:

1. ``miss_gt``: căn cứ chuẩn không nằm trong các dẫn chiếu của câu trả lời (``gt_hit=False``).
2. ``unfaithful``: judge đánh ``faithful=False`` (mâu thuẫn hoặc bịa so với căn cứ).
3. ``incorrect``: judge đánh ``correct="incorrect"`` dù trúng căn cứ và trung thực.
4. ``partial``: judge đánh ``correct="partial"`` (thiếu ý, điều kiện hoặc thời hạn).
5. ``pass``: judge đánh ``correct="correct"``.

Đầu vào: ``eval/raw/end_to_end/*.jsonl`` và ``eval/raw/judge_strict/*.jsonl``.

    python scripts/error_taxonomy.py                      # c1_audit và c2, judge chặt
    python scripts/error_taxonomy.py --judge-dir eval/raw/judge --configs c1 c2 c3
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
E2E_DIR = ROOT / "eval" / "raw" / "end_to_end"
CATEGORIES = ("miss_gt", "unfaithful", "incorrect", "partial", "pass")


def _load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _e2e_file(config: str, run_id: str) -> Path:
    for name in (f"{config}_r{run_id}.jsonl", f"{config}_sbv_testset_tvpl_r{run_id}.jsonl"):
        if (E2E_DIR / name).exists():
            return E2E_DIR / name
    raise FileNotFoundError(f"không có raw end-to-end cho {config} run {run_id}")


def classify(e2e_row: dict, verdict: dict) -> str:
    if not e2e_row.get("gt_hit"):
        return "miss_gt"
    if verdict.get("faithful") is False:
        return "unfaithful"
    label = verdict.get("correct")
    if label == "incorrect":
        return "incorrect"
    if label == "partial":
        return "partial"
    return "pass"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--judge-dir", default=str(ROOT / "eval" / "raw" / "judge_strict"))
    ap.add_argument("--configs", nargs="+", default=["c1_audit", "c2"])
    ap.add_argument("--out", default=str(ROOT / "eval" / "error_taxonomy.md"))
    args = ap.parse_args()

    judge_dir = Path(args.judge_dir)
    lines = [
        f"<!-- sinh bởi scripts/error_taxonomy.py từ {judge_dir.relative_to(ROOT)} -->",
        "| Nhóm | " + " | ".join(args.configs) + " |",
        "|---|" + "---:|" * len(args.configs),
    ]
    counts: dict[str, Counter[str]] = {}
    examples: dict[str, dict[str, set[int]]] = {}
    for cfg in args.configs:
        counts[cfg] = Counter()
        examples[cfg] = {c: set() for c in CATEGORIES}
        for judge_file in sorted(judge_dir.glob(f"{cfg}_r*.jsonl")):
            run_id = judge_file.stem.rsplit("_r", 1)[1]
            e2e = {row["task_id"]: row for row in _load(_e2e_file(cfg, run_id))}
            for rec in _load(judge_file):
                cat = classify(e2e[rec["task_id"]], rec.get("verdict") or {})
                counts[cfg][cat] += 1
                examples[cfg][cat].add(rec["task_id"])

    for cat in CATEGORIES:
        cells = []
        for cfg in args.configs:
            total = sum(counts[cfg].values()) or 1
            n = counts[cfg][cat]
            cells.append(f"{n}/{total} ({100 * n / total:.1f}%)")
        lines.append(f"| {cat} | " + " | ".join(cells) + " |")
    lines.append("")
    for cfg in args.configs:
        for cat in ("miss_gt", "unfaithful", "incorrect"):
            ids = ", ".join(str(t) for t in sorted(examples[cfg][cat]))
            lines.append(f"- {cfg} `{cat}` task_id: {ids or '(không có)'}")

    body = "\n".join(lines) + "\n"
    Path(args.out).write_text(body, encoding="utf-8")
    print(body)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
