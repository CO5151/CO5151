#!/usr/bin/env python3
"""Generate eval/summary.csv and a Markdown summary table from eval/raw/*.json."""

from __future__ import annotations

import csv
import json
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parent.parent
RAW_DIR = WORKSPACE / "eval" / "raw"
SUMMARY_CSV = WORKSPACE / "eval" / "summary.csv"

FIELDS = [
    "file",
    "mode",
    "top_k",
    "p2",
    "r2",
    "f2_2",
    "hit2",
    "r6",
    "hit6",
    "noise2",
    "avg_latency_ms",
]


def main() -> None:
    """Read retrieval raw JSON files and write eval/summary.csv."""
    rows: list[dict[str, str | int | float]] = []
    for path in sorted(RAW_DIR.glob("retrieval_*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for mode, summary in data.get("modes", {}).items():
            rows.append(
                {
                    "file": path.name,
                    "mode": mode,
                    "top_k": summary.get("top_k", data.get("top_k", 6)),
                    "p2": summary.get("p2", 0.0),
                    "r2": summary.get("r2", 0.0),
                    "f2_2": summary.get("f2_2", 0.0),
                    "hit2": summary.get("hit2", 0.0),
                    "r6": summary.get("r6", 0.0),
                    "hit6": summary.get("hit6", 0.0),
                    "noise2": summary.get("noise2", 0.0),
                    "avg_latency_ms": summary.get("avg_latency_ms", 0.0),
                }
            )

    SUMMARY_CSV.parent.mkdir(parents=True, exist_ok=True)
    with SUMMARY_CSV.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote {len(rows)} rows to {SUMMARY_CSV.relative_to(WORKSPACE)}")
    print("| File | Mode | P@2 | R@2 | F2@2 | Hit@2 | R@6 | Hit@6 | ms/q |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for r in rows:
        print(
            f"| {r['file']} | {r['mode']} | {float(r['p2']) * 100:.2f}% | "
            f"{float(r['r2']) * 100:.2f}% | {float(r['f2_2']):.4f} | "
            f"{float(r['hit2']) * 100:.1f}% | {float(r['r6']) * 100:.2f}% | "
            f"{float(r['hit6']) * 100:.1f}% | {float(r['avg_latency_ms']):.1f} |"
        )


if __name__ == "__main__":
    main()
