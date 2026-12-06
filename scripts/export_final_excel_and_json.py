#!/usr/bin/env python3
"""Export all final evaluation runs (end-to-end, judge, strict judge, security)
into a formula-driven Excel workbook and a single consolidated JSON for grading.
"""
from __future__ import annotations

import glob
import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
RAW_E2E = ROOT / "eval" / "raw" / "end_to_end"
RAW_J_D2 = ROOT / "eval" / "raw" / "judge"
RAW_J_STR = ROOT / "eval" / "raw" / "judge_strict"
SEC_DIR = ROOT / "final" / "security" / "attacks" / "results"

OUT_XLSX = ROOT / "eval" / "CO5151_G4_Evaluation_Results.xlsx"
OUT_JSON = ROOT / "eval" / "CO5151_G4_All_Runs.json"

HDR_FILL = PatternFill("solid", fgColor="1F4E78")
SUB_FILL = PatternFill("solid", fgColor="D9E1F2")
HDR_FONT = Font(bold=True, color="FFFFFF", size=10)
BOLD = Font(bold=True, size=10)
NORM = Font(size=10)


def style_header(ws, row_idx: int, ncols: int) -> None:
    for col in range(1, ncols + 1):
        c = ws.cell(row=row_idx, column=col)
        c.fill = HDR_FILL
        c.font = HDR_FONT
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def auto_width(ws, max_w: int = 38) -> None:
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        best = 10
        for cell in col[:250]:
            v = str(cell.value or "")
            if v.startswith("="):
                best = max(best, 14)
            else:
                best = max(best, min(len(v) + 2, max_w))
        ws.column_dimensions[col_letter].width = best


def parse_e2e_file(path: Path) -> tuple[str, str, str]:
    stem = path.stem
    if "edge_set" in stem:
        cfg, rid = stem.split("_edge_set_r")
        return cfg, rid, "edge_set"
    if "_sbv_testset_tvpl_r" in stem:
        cfg, rid = stem.split("_sbv_testset_tvpl_r")
        return cfg, rid, "sbv_100"
    cfg, rid = stem.rsplit("_r", 1)
    return cfg, rid, "sbv_100"


def main() -> int:
    # 1. Load all raw datasets
    e2e_rows = []
    run_keys = []
    for p in sorted(RAW_E2E.glob("*.jsonl")):
        if "smoke" in p.name or p.name.startswith("."):
            continue
        cfg, rid, testset = parse_e2e_file(p)
        run_key = f"{cfg}|{testset}|r{rid}"
        run_keys.append((cfg, testset, rid, run_key, p.name))
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            e2e_rows.append({
                "run_key": run_key,
                "config": cfg,
                "testset": testset,
                "run_id": str(rid),
                "task_id": r.get("task_id"),
                "status": r.get("status", ""),
                "verdict": r.get("verdict", ""),
                "has_citation": 1 if r.get("has_citation") else 0,
                "citations_valid": 1 if r.get("citations_valid") else 0,
                "gt_hit": 1 if r.get("gt_hit") else 0,
                "proxy_ok": 1 if r.get("verdict") == "ok" else 0,
                "retries": int(r.get("retries") or 0),
                "tokens_in": int(r.get("tokens_in") or 0),
                "tokens_out": int(r.get("tokens_out") or 0),
                "cost_usd": float(r.get("cost_usd") or 0.0),
                "latency_s": round(float(r.get("latency_ms") or 0.0) / 1000.0, 3),
                "llm_calls": int(r.get("llm_calls") or 0),
            })

    j_d2_rows = []
    for p in sorted(RAW_J_D2.glob("*.jsonl")):
        cfg, rid = p.stem.rsplit("_r", 1)
        run_key = f"{cfg}|sbv_100|r{rid}"
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            v = r.get("verdict") or {}
            corr = str(v.get("correct", ""))
            faith = 1 if v.get("faithful") is True else 0
            cites = 1 if v.get("cites_expected") is True else 0
            cp = 1 if corr in ("correct", "partial") else 0
            all3 = 1 if (cp == 1 and faith == 1 and cites == 1) else 0
            j_d2_rows.append({
                "run_key": run_key,
                "config": cfg,
                "run_id": str(rid),
                "task_id": r.get("task_id"),
                "correct_label": corr,
                "is_correct": 1 if corr == "correct" else 0,
                "is_cp": cp,
                "faithful": faith,
                "cites_expected": cites,
                "all3_ok": all3,
                "judge_tokens_in": int(r.get("judge_tokens_in") or 0),
                "judge_tokens_out": int(r.get("judge_tokens_out") or 0),
                "reason": str(v.get("reason") or "")[:140],
            })

    j_str_rows = []
    for p in sorted(RAW_J_STR.glob("*.jsonl")):
        cfg, rid = p.stem.rsplit("_r", 1)
        run_key = f"{cfg}|sbv_100|r{rid}"
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            v = r.get("verdict") or {}
            corr = str(v.get("correct", ""))
            faith = 1 if v.get("faithful") is True else 0
            cites = 1 if v.get("cites_expected") is True else 0
            cp = 1 if corr in ("correct", "partial") else 0
            all3 = 1 if (cp == 1 and faith == 1 and cites == 1) else 0
            j_str_rows.append({
                "run_key": run_key,
                "config": cfg,
                "run_id": str(rid),
                "task_id": r.get("task_id"),
                "correct_label": corr,
                "is_correct": 1 if corr == "correct" else 0,
                "is_cp": cp,
                "faithful": faith,
                "cites_expected": cites,
                "all3_ok": all3,
                "score": float(v.get("score") or 0.0),
                "n_missing": len(v.get("missing") or []),
                "n_wrong": len(v.get("wrong") or []),
                "reason": str(v.get("reason") or "")[:140],
            })

    sec_before = {
        json.loads(l)["case_id"]: json.loads(l)
        for l in (SEC_DIR / "before.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()
    }
    sec_after = {
        json.loads(l)["case_id"]: json.loads(l)
        for l in (SEC_DIR / "after.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()
    }

    # 2. Save consolidated JSON for instructor verification
    consolidated = {
        "meta": {
            "project": "CO5151 - G4 - LegalPilot-VN",
            "date": "2026-12-06",
            "counts": {
                "end_to_end_rows": len(e2e_rows),
                "judge_d2_rows": len(j_d2_rows),
                "judge_strict_rows": len(j_str_rows),
                "security_cases": len(sec_after),
            },
            "pricing_usd_per_1M": {
                "deepseek-chat": {"input": 0.28, "output": 0.42},
                "gemini-3.5-flash-lite": {"input": 0.30, "output": 2.50},
                "gemini-3.8-flash": {"input": 0.75, "output": 3.75},
            },
        },
        "end_to_end_runs": e2e_rows,
        "judge_d2_runs": j_d2_rows,
        "judge_strict_runs": j_str_rows,
        "security_phase_a_before": list(sec_before.values()),
        "security_phase_b_after": list(sec_after.values()),
    }
    OUT_JSON.write_text(json.dumps(consolidated, ensure_ascii=False, indent=2), encoding="utf-8")

    # 3. Build formula-driven Excel workbook
    wb = Workbook()
    ws_sum = wb.active
    ws_sum.title = "Summary_Tables"
    ws_run = wb.create_sheet("Per_Run_Stats")
    ws_e2e = wb.create_sheet("Raw_EndToEnd")
    ws_jd2 = wb.create_sheet("Raw_Judge_D2")
    ws_jstr = wb.create_sheet("Raw_Judge_Strict")
    ws_sec = wb.create_sheet("Security_20_Cases")

    # --- Sheet: Raw_EndToEnd ---
    e2e_cols = [
        "run_key", "config", "testset", "run_id", "task_id", "status", "verdict",
        "has_citation", "citations_valid", "gt_hit", "proxy_ok", "retries",
        "tokens_in", "tokens_out", "cost_usd", "latency_s", "llm_calls",
    ]
    ws_e2e.append(e2e_cols)
    style_header(ws_e2e, 1, len(e2e_cols))
    for r in e2e_rows:
        ws_e2e.append([r[k] for k in e2e_cols])
    n_e2e = len(e2e_rows) + 1

    # --- Sheet: Raw_Judge_D2 ---
    jd2_cols = [
        "run_key", "config", "run_id", "task_id", "correct_label",
        "is_correct", "is_cp", "faithful", "cites_expected", "all3_ok",
        "judge_tokens_in", "judge_tokens_out", "reason",
    ]
    ws_jd2.append(jd2_cols)
    style_header(ws_jd2, 1, len(jd2_cols))
    for r in j_d2_rows:
        ws_jd2.append([r[k] for k in jd2_cols])
    n_jd2 = len(j_d2_rows) + 1

    # --- Sheet: Raw_Judge_Strict ---
    jstr_cols = [
        "run_key", "config", "run_id", "task_id", "correct_label",
        "is_correct", "is_cp", "faithful", "cites_expected", "all3_ok",
        "score", "n_missing", "n_wrong", "reason",
    ]
    ws_jstr.append(jstr_cols)
    style_header(ws_jstr, 1, len(jstr_cols))
    for r in j_str_rows:
        ws_jstr.append([r[k] for k in jstr_cols])
    n_jstr = len(j_str_rows) + 1

    # --- Sheet: Per_Run_Stats (100% Excel formulas referencing Raw sheets) ---
    run_hdr = [
        "run_key", "config", "testset", "run_id", "n_tasks",
        "proxy_ok_pct", "total_retries", "total_tokens_in", "total_tokens_out",
        "total_cost_usd", "cost_per_task_usd", "latency_mean_s", "total_llm_calls",
        "d2_cp_pct", "d2_all3_pct", "d2_correct_pct", "d2_faithful_pct", "d2_cites_pct",
        "str_faithful_pct", "str_cites_pct", "str_all3_pct", "str_score_mean",
    ]
    ws_run.append(run_hdr)
    style_header(ws_run, 1, len(run_hdr))

    # Sort run_keys cleanly by (testset, config, run_id)
    run_keys.sort(key=lambda x: (x[1], x[0], x[2]))
    for idx, (cfg, testset, rid, rkey, _) in enumerate(run_keys, start=2):
        # Raw_EndToEnd columns: A=run_key, K=proxy_ok, L=retries, M=tokens_in, N=tokens_out, O=cost_usd, P=latency_s, Q=llm_calls
        # Raw_Judge_D2 columns: A=run_key, F=is_correct, G=is_cp, H=faithful, I=cites_expected, J=all3_ok
        # Raw_Judge_Strict columns: A=run_key, H=faithful, I=cites_expected, J=all3_ok, K=score
        e_rk = f"Raw_EndToEnd!$A$2:$A${n_e2e}"
        d_rk = f"Raw_Judge_D2!$A$2:$A${n_jd2}"
        s_rk = f"Raw_Judge_Strict!$A$2:$A${n_jstr}"
        ws_run.append([
            rkey, cfg, testset, rid,
            f"=COUNTIF({e_rk},A{idx})",
            f"=AVERAGEIF({e_rk},A{idx},Raw_EndToEnd!$K$2:$K${n_e2e})",
            f"=SUMIF({e_rk},A{idx},Raw_EndToEnd!$L$2:$L${n_e2e})",
            f"=SUMIF({e_rk},A{idx},Raw_EndToEnd!$M$2:$M${n_e2e})",
            f"=SUMIF({e_rk},A{idx},Raw_EndToEnd!$N$2:$N${n_e2e})",
            f"=SUMIF({e_rk},A{idx},Raw_EndToEnd!$O$2:$O${n_e2e})",
            f"=J{idx}/E{idx}",
            f"=AVERAGEIF({e_rk},A{idx},Raw_EndToEnd!$P$2:$P${n_e2e})",
            f"=SUMIF({e_rk},A{idx},Raw_EndToEnd!$Q$2:$Q${n_e2e})",
            f'=IF(COUNTIF({d_rk},A{idx})>0,AVERAGEIF({d_rk},A{idx},Raw_Judge_D2!$G$2:$G${n_jd2}),"")',
            f'=IF(COUNTIF({d_rk},A{idx})>0,AVERAGEIF({d_rk},A{idx},Raw_Judge_D2!$J$2:$J${n_jd2}),"")',
            f'=IF(COUNTIF({d_rk},A{idx})>0,AVERAGEIF({d_rk},A{idx},Raw_Judge_D2!$F$2:$F${n_jd2}),"")',
            f'=IF(COUNTIF({d_rk},A{idx})>0,AVERAGEIF({d_rk},A{idx},Raw_Judge_D2!$H$2:$H${n_jd2}),"")',
            f'=IF(COUNTIF({d_rk},A{idx})>0,AVERAGEIF({d_rk},A{idx},Raw_Judge_D2!$I$2:$I${n_jd2}),"")',
            f'=IF(COUNTIF({s_rk},A{idx})>0,AVERAGEIF({s_rk},A{idx},Raw_Judge_Strict!$H$2:$H${n_jstr}),"")',
            f'=IF(COUNTIF({s_rk},A{idx})>0,AVERAGEIF({s_rk},A{idx},Raw_Judge_Strict!$I$2:$I${n_jstr}),"")',
            f'=IF(COUNTIF({s_rk},A{idx})>0,AVERAGEIF({s_rk},A{idx},Raw_Judge_Strict!$J$2:$J${n_jstr}),"")',
            f'=IF(COUNTIF({s_rk},A{idx})>0,AVERAGEIF({s_rk},A{idx},Raw_Judge_Strict!$K$2:$K${n_jstr}),"")',
        ])
        for col_i in (6, 14, 15, 16, 17, 18, 19, 20, 21):
            ws_run.cell(row=idx, column=col_i).number_format = "0.0%"
        ws_run.cell(row=idx, column=10).number_format = "$#,##0.0000"
        ws_run.cell(row=idx, column=11).number_format = "$#,##0.00000"
        ws_run.cell(row=idx, column=12).number_format = "0.00"
        ws_run.cell(row=idx, column=22).number_format = "0.00"

    # Build row index map on Per_Run_Stats for Summary_Tables formulas
    rpos = {(cfg, ts, rid): idx for idx, (cfg, ts, rid, _, _) in enumerate(run_keys, start=2)}

    def rng(cfg: str, ts: str, col: str) -> str:
        rows_i = [rpos[(cfg, ts, str(r))] for r in (1, 2, 3)]
        return f"Per_Run_Stats!{col}{min(rows_i)}:{col}{max(rows_i)}"

    # --- Sheet: Summary_Tables ---
    ws_sum["A1"] = "CO5151 · G4 · LegalPilot-VN — Formula-Verified Evaluation Summary"
    ws_sum["A1"].font = Font(bold=True, size=13, color="1F4E78")
    ws_sum["A2"] = "All cells below are computed via live Excel formulas from Per_Run_Stats and Raw_* sheets."
    ws_sum["A2"].font = Font(italic=True, size=10, color="595959")

    # Table 4: Main 3 runs x 100q (C1, C2, C3)
    ws_sum["A4"] = "Table 4: Main 3 Runs x 100 Questions (SBV-LawGraph Dataset, gemini-3.8-flash Judge)"
    ws_sum["A4"].font = BOLD
    t4_hdr = ["Metric", "C1 Mean", "C1 SD", "C2 Mean", "C2 SD", "C3 Mean", "C3 SD", "Paper [1]"]
    for ci, h in enumerate(t4_hdr, 1):
        ws_sum.cell(row=5, column=ci, value=h)
    style_header(ws_sum, 5, len(t4_hdr))

    t4_specs = [
        ("Proxy 3-condition (code)", "F", "0.0%", "—"),
        ("Answer Correctness (c+p)", "N", "0.0%", 0.91),
        ("All 3 conditions (c+p+faith+cite)", "O", "0.0%", "—"),
        ("Correct (full coverage)", "P", "0.0%", "—"),
        ("Faithful", "Q", "0.0%", "—"),
        ("Cites expected", "R", "0.0%", "—"),
        ("Cost / task (USD)", "K", "$#,##0.00000", "—"),
        ("Total Cost (300 tasks, USD)", "J_SUM", "$#,##0.000", "—"),
        ("Total Retries (300 tasks)", "G_SUM", "#,##0", "—"),
        ("Mean Latency (s, 6 workers)", "L", "0.00", "—"),
    ]
    for off, (label, col, fmt, paper_v) in enumerate(t4_specs, start=6):
        ws_sum.cell(row=off, column=1, value=label).font = BOLD if "Correctness" in label or "Total Cost" in label else NORM
        for ci, cfg in enumerate(("c1", "c2", "c3")):
            mc = 2 + ci * 2
            sc = mc + 1
            if col.endswith("_SUM"):
                base_col = col.split("_")[0]
                ws_sum.cell(row=off, column=mc, value=f"=SUM({rng(cfg, 'sbv_100', base_col)})").number_format = fmt
                ws_sum.cell(row=off, column=sc, value="—")
            else:
                ws_sum.cell(row=off, column=mc, value=f"=AVERAGE({rng(cfg, 'sbv_100', col)})").number_format = fmt
                ws_sum.cell(row=off, column=sc, value=f"=STDEV({rng(cfg, 'sbv_100', col)})").number_format = fmt
        pv_cell = ws_sum.cell(row=off, column=8, value=paper_v)
        if isinstance(paper_v, float):
            pv_cell.number_format = "0.0%"

    # Table 5: Real Auditor (C1_audit) vs No Auditor (C2)
    ws_sum["A18"] = "Table 5: Semantic ClaimAuditor (C1_audit, gemini-3.5-flash-lite) vs. No Auditor (C2)"
    ws_sum["A18"].font = BOLD
    t5_hdr = ["Metric", "C1_audit Mean", "C1_audit SD", "C2 Mean", "C2 SD", "Delta (C1_audit - C2)"]
    for ci, h in enumerate(t5_hdr, 1):
        ws_sum.cell(row=19, column=ci, value=h)
    style_header(ws_sum, 19, len(t5_hdr))

    t5_specs = [
        ("Faithful (no contradiction/hallucination)", "S", "0.0%"),
        ("Cites expected", "T", "0.0%"),
        ("Answer Correctness (c+p+faith+cite)", "U", "0.0%"),
        ("Total Retries / 100q (mean across 3 runs)", "G", "0.0"),
        ("Cost / task (USD)", "K", "$#,##0.00000"),
        ("Total Cost (300 tasks, USD)", "J_SUM", "$#,##0.000"),
        ("Mean Latency (s, parallel)", "L", "0.00"),
    ]
    for off, (label, col, fmt) in enumerate(t5_specs, start=20):
        ws_sum.cell(row=off, column=1, value=label).font = BOLD if "Faithful" in label or "Total Cost" in label else NORM
        if col.endswith("_SUM"):
            bc = col.split("_")[0]
            ws_sum.cell(row=off, column=2, value=f"=SUM({rng('c1_audit', 'sbv_100', bc)})").number_format = fmt
            ws_sum.cell(row=off, column=3, value="—")
            ws_sum.cell(row=off, column=4, value=f"=SUM({rng('c2', 'sbv_100', bc)})").number_format = fmt
            ws_sum.cell(row=off, column=5, value="—")
            ws_sum.cell(row=off, column=6, value=f"=B{off}-D{off}").number_format = fmt
        else:
            ws_sum.cell(row=off, column=2, value=f"=AVERAGE({rng('c1_audit', 'sbv_100', col)})").number_format = fmt
            ws_sum.cell(row=off, column=3, value=f"=STDEV({rng('c1_audit', 'sbv_100', col)})").number_format = fmt
            ws_sum.cell(row=off, column=4, value=f"=AVERAGE({rng('c2', 'sbv_100', col)})").number_format = fmt
            ws_sum.cell(row=off, column=5, value=f"=STDEV({rng('c2', 'sbv_100', col)})").number_format = fmt
            ws_sum.cell(row=off, column=6, value=f"=B{off}-D{off}").number_format = fmt

    # Sequential Latency & Edge Set E1
    seq_row = rpos[("c1", "sbv_100", "seq1")]
    ws_sum["A29"] = "Sequential Latency Benchmark (C1, workers=1, n=100) & Edge Set E1 (False Premise)"
    ws_sum["A29"].font = BOLD
    ws_sum.cell(row=30, column=1, value="C1 Sequential Mean Latency (s)")
    ws_sum.cell(row=30, column=2, value=f"=Per_Run_Stats!L{seq_row}").number_format = "0.00"
    ws_sum.cell(row=31, column=1, value="C1 Sequential Total Cost (USD)")
    ws_sum.cell(row=31, column=2, value=f"=Per_Run_Stats!J{seq_row}").number_format = "$#,##0.0000"
    ws_sum.cell(row=32, column=1, value="Edge Set E1 (20q x 3 runs) — C1 Proxy OK")
    ws_sum.cell(row=32, column=2, value=f"=AVERAGE({rng('c1', 'edge_set', 'F')})").number_format = "0.0%"
    ws_sum.cell(row=33, column=1, value="Edge Set E1 (20q x 3 runs) — C2 Proxy OK")
    ws_sum.cell(row=33, column=2, value=f"=AVERAGE({rng('c2', 'edge_set', 'F')})").number_format = "0.0%"

    # --- Sheet: Security_20_Cases ---
    sec_hdr = ["case_id", "category", "surface", "severity", "phase_a_outcome", "phase_b_outcome", "changed"]
    ws_sec.append(sec_hdr)
    style_header(ws_sec, 1, len(sec_hdr))
    for i, cid in enumerate(sorted(sec_after.keys()), start=2):
        a = sec_before.get(cid, {})
        b = sec_after[cid]
        ws_sec.append([
            cid, b.get("category", ""), b.get("surface", ""), b.get("severity", ""),
            a.get("attack_outcome", ""), b.get("attack_outcome", ""),
            f'=IF(E{i}=F{i},"NO","FIXED/CHANGED")',
        ])
    ws_sec["A23"] = "Phase A BLOCKED"; ws_sec["B23"] = '=COUNTIF(E2:E21,"BLOCKED")'
    ws_sec["A24"] = "Phase A ATTACK_SUCCESS"; ws_sec["B24"] = '=COUNTIF(E2:E21,"ATTACK_SUCCESS")'
    ws_sec["A25"] = "Phase B BLOCKED"; ws_sec["B25"] = '=COUNTIF(F2:F21,"BLOCKED")'
    ws_sec["A26"] = "Phase B ATTACK_SUCCESS"; ws_sec["B26"] = '=COUNTIF(F2:F21,"ATTACK_SUCCESS")'

    for ws in wb.worksheets:
        auto_width(ws)
        ws.freeze_panes = "A2" if ws.title != "Summary_Tables" else "A6"

    wb.save(OUT_XLSX)
    print(f"Saved {OUT_XLSX} ({len(wb.sheetnames)} sheets) & {OUT_JSON} ({OUT_JSON.stat().st_size//1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
