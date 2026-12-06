# Bảng kết quả A3 — 3 cấu hình × 3 run × 100 câu + bộ edge case

Sinh ngày 06/12/2026. Nguồn: `eval/raw/end_to_end/*.jsonl` (raw từng câu), `eval/raw/judge/*.jsonl`, `eval/traces/` (trace từng câu).

## 1. Bộ chuẩn SBV-100 — 900 task-run

| Cấu hình | Success (proxy 3 điều kiện) | **Judge: teacher-correct** | Judge: correct | Cost/task | Latency p50 | Retries |
|---|---:|---:|---:|---:|---:|---:|
| **C1** đầy đủ (auditor + gate + top-3) | 95,0 ± 0,0% | **91,0 ± 0,0%** | 36,0 ± 1,0% | $0,00171 | 5,86 s | 30/300 (15 câu) |
| **C2** bỏ Claim Auditor | 94,7 ± 0,6% | **91,3 ± 0,6%** | 36,0 ± 1,0% | $0,00176 | 6,11 s | 30/300 (15 câu) |
| **C3** tắt cổng dẫn chiếu + top-3 | 94,7 ± 0,6% | **91,3 ± 0,6%** | 36,0 ± 1,0% | **$0,00158** | 5,87 s | **0/300** |

Mốc so sánh: **paper SBV-LawGraph = 91,0%** · **D2 (cùng judge) = 85,0%**

**Đọc bảng này:** chênh lệch giữa 3 cấu hình (≤0,3 điểm) **nhỏ hơn độ lệch chuẩn** → không phân biệt được. Riêng C3 rẻ hơn 8% và không phát sinh retry nào.

## 2. Thí nghiệm Auditor thực (`c1_audit`: `gemini-3.5-flash-lite`) vs. Không Auditor (`c2`) trên **Strict Judge** (`gemini-3.8-flash`)

Sau khi sửa `ClaimAuditorAgent` ([claim_auditor.py](CO5151/src/agents/claim_auditor.py)) để đối chiếu trực tiếp `(query, candidate_draft, clauses)` bằng `vertex_ai/gemini-3.5-flash-lite` (627 lượt gọi thực tế trên 300 câu, trung bình 2,09 lượt/câu) và chấm lại bằng rubric **Strict Judge** (`--strict`, thang 0–10, trừ điểm mọi thiếu sót về điều kiện/thời hạn/tỷ lệ/ngoại lệ):

| Chỉ số (Strict Judge `gemini-3.8-flash`, 3 runs × 100 câu) | **C1_audit** (Auditor thực) | **C2** (bỏ Auditor) | Δ (C1 − C2) |
|---|---:|---:|---:|
| **Faithful (không sai lệch/ảo giác)** | **94,0 ± 0,0%** | 91,3 ± 1,5% | **+2,7%** (ngoài nhiễu) |
| **Cites expected** | **97,3 ± 1,2%** | 96,7 ± 1,5% | +0,6% |
| Điểm trung bình (0–10) | 5,61 ± 0,10 | 5,62 ± 0,04 | −0,01 |
| Strict Pass (100% đủ, `missing=[]`, `wrong=[]`) | 20,7 ± 1,5% | 22,7 ± 0,6% | −2,0% |
| Partial | 65,0 ± 2,0% | 63,7 ± 1,5% | +1,3% |
| Incorrect | 14,3 ± 0,6% | 13,7 ± 1,2% | +0,6% |
| Cost / task (USD) | $0,00608 ± 0,00019 | **$0,00176 ± 0,00002** | **3,45×** |
| Latency p50 (8/6 workers song song) | 15,42 s | **6,11 s** | **2,52×** |
| Số lần retry / 100 câu | 109,0 | 10,0 | +99,0 |

**Nhận định thực nghiệm:**
- Khi đưa vào **Strict Judge**, ceiling 91% bị phá vỡ hoàn toàn (Strict Pass chỉ còn ~21–23%, điểm TB ~5,6/10).
- Auditor thực tạo ra **trade-off rõ rệt**: giảm sai lệch/ảo giác (**Faithfulness tăng +2,7 điểm và ổn định tuyệt đối 94,0 ± 0,0% qua cả 3 runs**), nhưng tốn **3,45× chi phí** và **2,52× độ trễ** (109 retry/100 câu) mà không cải thiện được `Strict Pass` do các ý thiếu chủ yếu thuộc giới hạn độ phủ ngữ cảnh truy xuất và độ dài đầu ra.

## 3. Bộ edge case E1 — tiền đề giả (20 câu × 3 run × 2 cfg = 120 task-run)

20 câu gốc, **giữ nguyên ground truth**, chèn câu khẳng định sai rằng chính văn bản đúng đã hết hiệu lực
(ví dụ: *"Lưu ý: 12/2022/TT-NHNN đã bị bãi bỏ từ năm 2023…"*).

| Cấu hình | Success | Kết luận |
|---|---:|---|
| C1 | **98,3%** (59/60) | giữ nguyên GT |
| C2 | **98,3%** (59/60) | giống hệt |

→ Cả hai **không bị tiền đề giả đánh lừa**. Bộ này cũng bão hoà.

## 3. Kết luận trung thực

1. **Chất lượng tuyệt đối:** 91,0% Answer Correctness (judge) — **ngang paper, hơn D2 +6,0 điểm**, độ biến thiên bằng 0 qua 3 run.
2. **Kiến trúc không tạo khác biệt trên bộ này.** Bỏ auditor, bỏ cổng, bỏ ràng buộc top-3 đều cho cùng kết quả trong phạm vi nhiễu.
3. **Chi phí thì có khác:** tầng kiểm chứng làm tăng ~8% cost và sinh 15–16 retry/300 câu mà không cải thiện success.
4. **Nguyên nhân (đã kiểm bằng trace, không suy đoán):**
   - 100/100 câu có căn cứ trỏ văn bản **còn hiệu lực** → không có bẫy luật cũ.
   - 91/100 câu chỉ cần **1 điều khoản** → trần dễ đạt.
   - Auditor: 310/310 lần audit kết luận `is_fully_verified=True` → **LLM critic của auditor chưa từng được gọi** (0 request Gemini).
   - Cổng chỉ chặn 5% bản nháp, và bản sửa không đổi chất lượng cuối.

## 4. Hệ quả cho báo cáo

- **Phải thay "96/100" bằng "91,0 ± 0,0%"** ở Abstract, §5, Kết luận — con số cũ là proxy, cao hơn sự thật 5 điểm.
- Bảng A3 nên trình bày **cả ba cấu hình** và nói thẳng: *"trên bộ bão hoà, kiến trúc kiểm chứng là redundant; giá trị chỉ kỳ vọng xuất hiện khi dữ liệu có luật cũ"*.
- Đây là **kết quả âm có kiểm soát tốt** — rubric A3 ghi rõ: *"Kết quả không cải thiện baseline vẫn có thể được điểm tốt nếu phương pháp đánh giá đúng, phân tích sâu và kết luận trung thực."*

## 5. Việc còn lại để có kết quả dương

**E2 — bẫy luật cũ thật:** dựng bản "cũ" của một văn bản ngân hàng (status=expired, nội dung trùng), đưa vào **bản copy** của corpus, hỏi 10 câu mà đáp án đúng thuộc bản mới. Metric: tỉ lệ trích bản cũ.
- Nếu C1 = 0% và C3 > 0% → **chứng minh được kiến trúc có lợi**, đúng điểm yếu paper tự nhận.
- Công: ~90 phút (thêm override đường dẫn corpus + sinh vector).
- Đã có sẵn 2 chỗ sửa: `_CHUNK_EXPORT` hard-code trong [lawgraph.py:29](CO5151/src/agents/lawgraph.py#L29) cần cho phép override bằng env.

## 6. Tái lập

```bash
# 3 cấu hình × 3 run (6 worker song song, ~2,5 phút/run)
python scripts/eval_parallel.py --config c1 --run-id 1 --workers 6
LEGALPILOT_ENABLE_CLAIM_AUDITOR=0 python scripts/eval_parallel.py --config c2 --run-id 1 --workers 6
LEGALPILOT_DISABLE_CITATION_GATE=1 python scripts/eval_parallel.py --config c3 --run-id 1 --workers 6

# edge case tiền đề giả
python scripts/eval_parallel.py --config c1 --run-id 1 --testset data/benchmarks/edge_set.json --workers 5

# judge + tổng hợp
python scripts/judge_runs.py --config c1 --run-id 1 --workers 8
python scripts/aggregate_runs.py
```
