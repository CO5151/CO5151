#!/usr/bin/env python3
"""Tổng hợp raw JSONL của eval_parallel.py -> bảng Mean ± SD + cost/latency (A3).

    python scripts/aggregate_runs.py

Xuất:
  eval/end_to_end_summary.csv          — từng run
  eval/end_to_end_summary.md           — bảng cho báo cáo (copy thẳng vào LaTeX)
"""
from __future__ import annotations

import json
import statistics as st
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "eval" / "raw" / "end_to_end"

METRICS = {
    "success": lambda r: 1.0 if r.get("verdict") == "ok" else 0.0,
    "abstain": lambda r: 1.0 if r.get("abstain") else 0.0,
    "citation_presence": lambda r: 1.0 if r.get("has_citation") else 0.0,
    "citation_validity": lambda r: 1.0 if r.get("citations_valid") else 0.0,
    "gt_hit": lambda r: 1.0 if r.get("gt_hit") else 0.0,
}


def load(config: str) -> dict[str, list[dict]]:
    runs: dict[str, list[dict]] = {}
    for f in sorted(RAW.glob(f"{config}_r*.jsonl")):
        rid = f.stem.split("_r", 1)[1]
        if not rid.isdigit():
            continue  # bỏ file smoke
        rows = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
        if rows:
            runs[rid] = rows
    return runs


def summarise(rows: list[dict]) -> dict:
    out = {}
    for name, fn in METRICS.items():
        out[name] = 100.0 * sum(fn(r) for r in rows) / len(rows)
    out["n"] = len(rows)
    out["cost_usd"] = sum(r.get("cost_usd", 0.0) for r in rows)
    out["cost_per_task"] = out["cost_usd"] / out["n"]
    out["tokens_in"] = sum(r.get("tokens_in", 0) for r in rows)
    out["tokens_out"] = sum(r.get("tokens_out", 0) for r in rows)
    lat = sorted(r.get("latency_ms", 0) / 1000 for r in rows)
    out["latency_p50"] = lat[len(lat) // 2]
    out["latency_mean"] = sum(lat) / len(lat)
    out["errors"] = sum(1 for r in rows if r.get("verdict") == "error")
    return out


def main() -> int:
    data = {"c1": load("c1"), "c2": load("c2")}
    per_run: dict[tuple[str, str], dict] = {}
    for cfg, runs in data.items():
        for rid, rows in runs.items():
            per_run[(cfg, rid)] = summarise(rows)

    # CSV từng run
    csv = ["config,run,n,success,abstain,citation_presence,citation_validity,gt_hit,"
           "cost_usd,cost_per_task,latency_p50,latency_mean,errors"]
    for (cfg, rid), s in sorted(per_run.items()):
        csv.append(f"{cfg},{rid},{s['n']},{s['success']:.1f},{s['abstain']:.1f},"
                   f"{s['citation_presence']:.1f},{s['citation_validity']:.1f},{s['gt_hit']:.1f},"
                   f"{s['cost_usd']:.6f},{s['cost_per_task']:.8f},{s['latency_p50']:.2f},"
                   f"{s['latency_mean']:.2f},{s['errors']}")
    (ROOT / "eval" / "end_to_end_summary.csv").write_text("\n".join(csv) + "\n", encoding="utf-8")

    # Bảng markdown: mean ± SD qua các run
    def agg(cfg: str, key: str) -> tuple[float, float]:
        vals = [s[key] for (c, _), s in per_run.items() if c == cfg]
        return (st.mean(vals), st.stdev(vals) if len(vals) > 1 else 0.0)

    lines = ["| Chỉ số | C1 (có Auditor) | C2 (bỏ Auditor) | Δ |",
             "|---|---:|---:|---:|"]
    for key, label, unit in [
        ("success", "Success (3 điều kiện)", "%"),
        ("abstain", "Abstain", "%"),
        ("citation_presence", "Citation presence", "%"),
        ("citation_validity", "Citation validity", "%"),
        ("gt_hit", "Trúng căn cứ (gt_hit)", "%"),
    ]:
        m1, s1 = agg("c1", key)
        m2, s2 = agg("c2", key)
        lines.append(f"| {label} | {m1:.1f} ± {s1:.1f}{unit} | {m2:.1f} ± {s2:.1f}{unit} | {m2 - m1:+.1f} |")
    for key, label, fmt in [
        ("cost_per_task", "Cost / task", "${:.5f}"),
        ("latency_p50", "Latency / task (p50)", "{:.2f} s"),
        ("latency_mean", "Latency / task (mean)", "{:.2f} s"),
    ]:
        m1, s1 = agg("c1", key)
        m2, s2 = agg("c2", key)
        lines.append(f"| {label} | {fmt.format(m1)} ± {fmt.format(s1)} | {fmt.format(m2)} ± {fmt.format(s2)} | — |")

    n1 = len([1 for (c, _) in per_run if c == "c1"])
    n2 = len([1 for (c, _) in per_run if c == "c2"])
    header = (f"<!-- sinh bởi scripts/aggregate_runs.py · C1: {n1} run · C2: {n2} run · "
              f"100 câu/run · 6 worker song song (chất lượng); latency p50 lấy từ các run này -->\n")
    body = header + "\n".join(lines) + "\n"
    (ROOT / "eval" / "end_to_end_summary.md").write_text(body, encoding="utf-8")
    print(body)

    # kiểm tra chênh lệch có ngoài 1 SD không
    m1, s1 = agg("c1", "success")
    m2, s2 = agg("c2", "success")
    se = ((s1 ** 2 / max(n1, 1)) + (s2 ** 2 / max(n2, 1))) ** 0.5
    print(f"Δsuccess = {m2 - m1:+.1f} điểm; SD gộp ~{se:.1f} (SE) -> "
          f"{'NGOÀI' if abs(m2 - m1) > 2 * se else 'TRONG'} khoảng nhiễu 2·SE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
