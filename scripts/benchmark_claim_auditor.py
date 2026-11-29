"""Offline benchmark for ClaimAuditorAgent. Run with python -m scripts.benchmark_claim_auditor."""

from __future__ import annotations

import argparse
import json
import logging
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from unittest.mock import patch

from src.agents import claim_auditor
from src.agents.claim_auditor import ClaimAuditorAgent
from src.core.doc_ids import canonical_doc_id
from src.core.statute_status import is_active_status

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK_DIR = ROOT / "data/benchmarks"
SBV_TESTSET = BENCHMARK_DIR / "sbv_testset_tvpl.json"
PROVISION_EXPORT = ROOT / "data/processed/qdrant_chunks_export.json"


@dataclass(frozen=True)
class Case:
    name: str
    clauses: list[dict[str, str | None]]
    expected: bool
    draft: str = ""
    vbpl_status: str | None = None
    expected_lookups: int = 0
    metadata: dict = field(default_factory=dict)


def provision(**fields: str) -> dict[str, str | None]:
    return {
        "doc_id": "BENCH/01",
        "article": "Điều 3",
        "content": "Thời hạn nộp báo cáo là 10 ngày.",
        "status": "active",
        **fields,
    }


def synthetic_cases() -> list[Case]:
    evidence = [provision()]
    return [
        Case("active", evidence, True),
        Case("in_force_alias", [provision(status=" IN_FORCE ")], True),
        Case("expired", [provision(status="expired")], False),
        Case("revocation_metadata", [provision(revoked_by="BENCH/02")], False),
        Case("unknown_status", [provision(status="unknown")], False),
        Case("short_evidence", [provision(content="")], False),
        Case("empty_evidence", [], False),
        Case("mixed_evidence", [provision(), provision(status="expired")], False),
        Case("vbpl_expired", evidence, False, vbpl_status="expired", expected_lookups=1),
        Case("vbpl_not_in_force", evidence, False, vbpl_status="not_in_force", expected_lookups=1),
        Case("vbpl_partial_expiry", evidence, False, vbpl_status="partially_expired", expected_lookups=1),
        Case(
            "vbpl_active_deduplicated",
            [provision(status="unknown"), provision(doc_id=" bench/01 ", article="Điều 4")],
            True,
            vbpl_status="active",
            expected_lookups=1,
        ),
        Case("supported_draft", evidence, True, "Theo Điều 3 BENCH/01, hạn nộp là 10 ngày."),
        Case("contradicted_draft", evidence, False, "Theo Điều 3 BENCH/01, hạn nộp là 90 ngày."),
        Case("absent_article", evidence, False, "Theo Điều 99 BENCH/01, hạn nộp là 10 ngày."),
    ]



def sbv_cases() -> list[Case]:
    """Audit reference answers against the matching articles in the local snapshot."""
    questions = json.loads(SBV_TESTSET.read_text(encoding="utf-8"))
    chunks = json.loads(PROVISION_EXPORT.read_text(encoding="utf-8"))
    evidence_by_article = defaultdict(list)
    for chunk in chunks:
        payload = chunk["payload"]
        doc_id = canonical_doc_id(payload["doc_id"])
        article = str(payload["article_number"])
        evidence_by_article[f"{doc_id}_{article}"].append({
            "doc_id": doc_id,
            "article": f"Điều {article}",
            "article_title": payload.get("title", ""),
            "content": payload.get("raw_clause") or payload.get("text") or "",
            "status": payload.get("status", "unknown"),
            "revoked_by": payload.get("revoked_by"),
        })

    cases = []
    for question in questions:
        question_id = question["question_id"]
        required = []
        for citation in question["relevant_articles"]:
            doc_id, article = citation.rsplit("_", 1)
            required.append(f"{canonical_doc_id(doc_id)}_{article}")
        required = list(dict.fromkeys(required))
        available = [citation for citation in required if citation in evidence_by_article]
        missing = [citation for citation in required if citation not in evidence_by_article]
        clauses = [clause for citation in available for clause in evidence_by_article[citation]]
        # The reference answer is the positive draft. Its expected verdict comes from
        # article coverage and the snapshot's status metadata.
        expected = bool(required) and not missing and all(
            clause["content"].strip()
            and is_active_status(clause["status"], clause["revoked_by"])
            for clause in clauses
        )
        cases.append(Case(
            name=f"sbv_{question_id:03d}",
            clauses=clauses,
            expected=expected,
            draft=question["reference_answer"],
            metadata={
                "question_id": question_id,
                "question": question["question"],
                "required_articles": required,
                "available_articles": available,
                "missing_articles": missing,
            },
        ))
    return cases


def benchmark(cases: list[Case], runs: int) -> dict:
    rows = []
    with (
        patch.object(claim_auditor, "verify_vbpl_status") as vbpl,
        patch("src.agents.base.invoke_adk_agent", return_value="") as critic,
        patch("src.agents.base.get_llm", return_value=None),
    ):
        agent = ClaimAuditorAgent()
        for case in cases:
            vbpl.return_value = {
                "status": case.vbpl_status,
                "is_in_force": case.vbpl_status in {"active", "partially_expired"},
                "source": "benchmark_fixture",
            }
            timings = []
            results = []
            for _ in range(runs):
                vbpl.reset_mock()
                critic.reset_mock()
                result = agent.execute({
                    "clauses": case.clauses,
                    "draft": case.draft,
                    "enable_live_vbpl": case.vbpl_status is not None,
                })
                if not result.success:
                    raise RuntimeError(f"{case.name}: {result.error}")
                timings.append(result.execution_time_ms)
                results.append((
                    result.data.is_fully_verified,
                    result.data.grounding_rate,
                    vbpl.call_count,
                    critic.call_count,
                ))
            if len(set(results)) != 1:
                raise RuntimeError(f"Unstable audit result for {case.name}: {set(results)}")
            verified, grounding, lookups, critiques = results[0]
            rows.append({
                "case": case.name,
                **case.metadata,
                "provision_count": len(case.clauses),
                "expected_verified": case.expected,
                "actual_verified": verified,
                "grounding_rate": grounding,
                "expected_vbpl_calls": case.expected_lookups,
                "vbpl_calls": lookups,
                "critic_calls": critiques,
                "median_ms": round(statistics.median(timings), 4),
                "p95_ms": round(statistics.quantiles(timings, n=20, method="inclusive")[18], 4),
            })
    accepted = [row for row in rows if row["actual_verified"]]
    return {
        "runs_per_case": runs,
        "cases": len(rows),
        "correct": sum(row["expected_verified"] == row["actual_verified"] for row in rows),
        "false_accepts": sum(not row["expected_verified"] for row in accepted),
        "false_rejects": sum(
            row["expected_verified"] and not row["actual_verified"] for row in rows
        ),
        "vbpl_call_count_mismatches": sum(
            row["expected_vbpl_calls"] != row["vbpl_calls"] for row in rows
        ),
        "results": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=("sbv", "synthetic"), default="sbv")
    parser.add_argument("--runs", type=int, default=100, help="Timed executions per case")
    args = parser.parse_args()
    if args.runs < 2:
        parser.error("--runs must be at least 2")
    logging.disable(logging.CRITICAL)
    if args.suite == "sbv":
        cases = sbv_cases()
        output = BENCHMARK_DIR / "claim_auditor_sbv_100_results.json"
        sources = {
            "drafts_and_reference_articles": str(SBV_TESTSET.relative_to(ROOT)),
            "article_evidence": str(PROVISION_EXPORT.relative_to(ROOT)),
        }
        expected_verdict_rule = (
            "All reference articles must have evidence in the local snapshot, "
            "and the supplied provisions must have nonempty text and active status."
        )
    else:
        cases = synthetic_cases()
        output = BENCHMARK_DIR / "claim_auditor_synthetic_results.json"
        sources = {"fixtures": str(Path(__file__).resolve().relative_to(ROOT))}
        expected_verdict_rule = "Hand-labeled synthetic cases."

    report = {
        "suite": args.suite,
        "mode": "offline; VBPL and critic calls are stubbed",
        "sources": sources,
        "expected_verdict_rule": expected_verdict_rule,
        **benchmark(cases, args.runs),
    }
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "results"}, indent=2))
    print(f"Saved per-case results to {output}")


if __name__ == "__main__":
    main()
