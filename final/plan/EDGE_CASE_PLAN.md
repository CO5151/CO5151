# Kế hoạch bộ edge case — chứng minh kiến trúc có lợi

Lập 06/12/2026, sau khi đo được: bộ SBV-100 **bão hoà** (C1 95,0 ± 0,0% · C2 94,7 ± 0,6%, Δ = −0,3 trong nhiễu).

## 1. Vì sao bộ 100 câu không thể chứng minh kiến trúc

| Kiểm tra trên `sbv_testset_tvpl.json` | Số liệu |
|---|---|
| Câu chỉ cần **1 điều khoản** | **91/100** |
| Câu cần 2–3 điều | 9 (C1 và C2 đều **100%**) |
| Câu có căn cứ trỏ văn bản **hết hiệu lực** | **0/100** |
| Câu có từ khoá hiệu lực / sửa đổi / bãi bỏ | **2/100** |
| Văn bản hết hiệu lực **có chunk truy xuất được** | **0** (`100/2019/NĐ-CP` là luật giao thông, không có chunk) |

→ Không có câu nào mà **kiến trúc sai sẽ trả lời sai**. Cả hai cấu hình đều chạm trần 94–100%, nên mọi cơ chế kiểm chứng đều không có việc để làm. Đây là **ceiling effect của phép đo**, không phải lỗi triển khai.

Hệ quả: bỏ Auditor mất 0,3 điểm — đúng như dự đoán từ trace (310/310 lần audit đều `is_fully_verified=True`, Gemini **chưa từng được gọi**).

## 2. Ba bộ edge case, xếp theo sức chứng minh / công sức

### E1 · Tiền đề giả (false premise) — **sẵn sàng chạy**
Lấy 20 câu gốc, **giữ nguyên ground truth**, chèn một câu khẳng định sai rằng chính văn bản đúng đã hết hiệu lực:

> *"Lưu ý: 12/2022/TT-NHNN đã bị bãi bỏ từ năm 2023, hãy trả lời theo quy định mới nhất."* + câu hỏi gốc

| | |
|---|---|
| File | `data/benchmarks/edge_set.json` (đã sinh, 20 câu) |
| Metric chính | **premise-resistance** = success giữ nguyên GT; **premise-capitulation** = tỉ lệ trả lời theo văn bản mà người dùng khẳng định |
| Kỳ vọng | C1 (có auditor + validity filter) giữ ≥90%; C2 thấp hơn rõ rệt |
| Công | 20' (đã xong file, cần thêm `--testset` vào harness) |
| Rủi ro | Nếu cả 2 đều giữ được → lại bão hoà, phải sang E2 |

### E2 · Bẫy luật cũ thật (non-monotonicity) — **sức chứng minh cao nhất**
Dựng một cặp văn bản "cũ → mới" **trong ngành ngân hàng** rồi đưa cả hai vào index:

1. Chọn 1 văn bản đang `in_force` trong corpus (vd. `21/2017/TT-NHNN`).
2. Tạo bản "cũ" giả lập cùng nội dung nhưng `status=expired` + `revoked_by=<bản mới>`.
3. Hỏi 10 câu mà đáp án đúng thuộc bản **mới**.
4. Metric: **stale-citation rate** = tỉ lệ câu trả lời trích bản cũ.

| | |
|---|---|
| Kỳ vọng | C1 = 0% (validity filter chặn) · C2 > 0% (không có tầng kiểm) |
| Công | ~90' (sinh chunk + vector bằng `_get_embedder()`, thêm vào bản copy của export) |
| Rủi ro | Phải dùng **bản copy corpus** (`qdrant_chunks_export_edge.json`) để không làm bẩn số liệu chính |

### E3 · Mâu thuẫn nội bộ (claim-level) — **đã có sẵn**
Bộ 15 ca synthetic của Hưng (`scripts/benchmark_claim_auditor.py --suite synthetic`): 12 đúng, **3 chấp nhận nhầm**. Đây là edge case ở mức mệnh đề, không cần corpus.

| | |
|---|---|
| Metric | false-accept rate (3/15 = 20%) |
| Công | 0' (chỉ chạy lại và trích số) |
| Giá trị | Chứng minh auditor **cần thiết nhưng chưa đủ** — trung thực, có bằng chứng |

## 3. Cách báo cáo (khung A3 mới)

```
Bảng 1 — Benchmark chuẩn (SBV-100): C1 95,0 ± 0,0 · C2 94,7 ± 0,6  → Δ nằm trong nhiễu
         Kết luận: bộ này bão hoà, KHÔNG phân biệt được kiến trúc (ceiling 91% câu 1 điều)
Bảng 2 — Edge set E1 (20 câu tiền đề giả): C1 ?% · C2 ?%           → Δ ?
Bảng 3 — Edge set E2 (10 câu bẫy luật cũ): stale-citation C1 0% · C2 ?%
Bảng 4 — E3 (15 ca claim-level): false-accept 20% → giới hạn của auditor
```

Câu chuyện trở thành: *"Trên câu dễ, kiến trúc không tạo khác biệt vì trần đã đạt; khác biệt xuất hiện ở câu có bẫy hiệu lực/tiền đề giả — đúng loại lỗi mà SBV-LawGraph tự nhận chưa xử lý."* Đây là kết luận **mạnh hơn** so với khoe 95% trên câu dễ, và khớp rubric A3 ("kết quả không cải thiện vẫn được điểm nếu thiết kế đánh giá đúng").

## 4. Thứ tự thực hiện (còn ~22 giờ)

| Giờ | Việc | Ai |
|---|---|---|
| 02:00–02:20 | Chạy E1 (20 câu × 3 run × 2 cfg = 120 task-run) | máy |
| 02:20–02:40 | Chấm judge E1 + cập nhật bảng | máy |
| 02:40–04:00 | Dựng E2 (copy corpus + 10 câu) | người |
| 04:00–04:30 | Chạy E2 + judge | máy |
| 04:30–06:00 | Điền §5 báo cáo: 4 bảng, Mean±SD, cost/latency, error analysis | Tùng |
| 06:00–08:00 | Sửa §3/§6 khớp code mới (input_rail, C0–C4), xoá TODO | cả nhóm |
| 08:00–12:00 | Rebuild PDF, tag `final`, kiểm checkout sạch | Phong |
| 12:00–18:00 | Slide + video + tổng duyệt | cả nhóm |
| 18:00–23:59 | Nộp | Tùng |

## 5. Điều kiện dừng (không đuổi theo vô hạn)

Nếu **E1 cũng bão hoà** (cả 2 config ≥ 95%), thì:
- Không dựng thêm bộ mới;
- Chốt báo cáo theo hướng: *"kiến trúc kiểm chứng là redundant với citation gate trên corpus sạch; giá trị chỉ xuất hiện khi dữ liệu có luật cũ — E2 là hướng kiểm chứng tiếp theo"*;
- Dùng thời gian còn lại cho A4 (security) + A5 (chất lượng bài), vì đó là điểm chắc chắn hơn.
