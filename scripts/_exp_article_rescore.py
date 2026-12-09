"""Thí nghiệm: chấm lại theo TOÀN VĂN điều thay vì chunk tốt nhất.

Với mỗi câu hỏi:
  1. lấy top-N chunk từ Qdrant (N lớn),
  2. gom các chunk cùng (doc_id, article_number) thành văn bản điều,
  3. tính cosine(query, văn bản điều) và xếp hạng lại,
  4. đo P@2 / F2@2 / Hit@2 trên 100 câu.

Chỉ đọc dữ liệu, không sửa pipeline. So sánh với baseline (chunk tốt nhất).
"""

import json
import re
import sys

import numpy as np
from qdrant_client import QdrantClient

sys.path.insert(0, ".")
from src.agents.lawgraph import _get_embedder  # noqa: E402
from src.evaluation.metrics import f2_at_k, hit_at_k, precision_at_k  # noqa: E402

COLL = "vietnamese_legal_clauses"
TOPK = 6
POOL = 40

qs = json.load(open("data/benchmarks/sbv_testset_tvpl.json", encoding="utf-8"))
client = QdrantClient(host="localhost", port=6333, check_compatibility=False)
model = _get_embedder()


def nd(s):
    return re.sub(r"\s+", "", str(s).lower().replace("đ", "d"))


def na(a):
    m = re.search(r"(\d+)", str(a))
    return str(int(m.group(1))) if m else str(a)


def pair(x):
    x = str(x)
    dd, aa = x.split(":", 1) if ":" in x else x.rsplit("_", 1)
    return nd(dd), na(aa)


def run(mode: str) -> dict:
    P = F = H = 0.0
    for q in qs:
        vec = model.encode([q["question"]], normalize_embeddings=True)[0]
        resp = client.query_points(
            collection_name=COLL, query=[float(x) for x in vec],
            limit=POOL, with_payload=True,
        )
        hits = resp.points
        groups: dict[tuple[str, str], dict] = {}
        for h in hits:
            p = h.payload or {}
            key = (p.get("doc_id", ""), str(p.get("article_number", "")))
            g = groups.setdefault(key, {"text": [], "best": 0.0})
            g["text"].append(str(p.get("text") or ""))
            g["best"] = max(g["best"], float(h.score))

        if mode == "chunk_best":
            order = sorted(groups.items(), key=lambda kv: -kv[1]["best"])
        else:  # article_full: cosine với toàn văn điều (cắt 4000 ký tự)
            keys = list(groups)
            texts = [" ".join(groups[k]["text"])[:4000] for k in keys]
            E = model.encode(texts, normalize_embeddings=True, batch_size=32)
            sims = E @ vec
            order = [(keys[i], groups[keys[i]]) for i in np.argsort(-sims)]

        ret = [f"{k[0]}:Điều {k[1]}" for k, _ in order[:TOPK]]
        gt = q["relevant_articles"]
        P += precision_at_k(ret, gt, 2)
        F += f2_at_k(ret, gt, 2)
        H += hit_at_k(ret, gt, 2)
    n = len(qs)
    return {"P@2": round(100 * P / n, 1), "F2@2": round(F / n, 4), "Hit@2": round(100 * H / n, 1)}


if __name__ == "__main__":
    for m in ("chunk_best", "article_full"):
        print(m, run(m), flush=True)
