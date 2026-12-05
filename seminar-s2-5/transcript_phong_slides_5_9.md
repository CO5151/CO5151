# Transcript Thuyết Trình Seminar S2-5 — Phần I: Cơ Chế Alignment (RLHF & Constitutional AI)

- **Người trình bày:** Nguyễn Trung Phong (Nhóm G4)
- **Phạm vi:** Slides 5–9 (+ Backup 1 & Q&A Core Readings)
- **Thời lượng chuẩn:** **8 phút** (~1.100 từ nói — tốc độ nói tự nhiên ~135–140 từ/phút, có tính nhịp nghỉ chỉ hình)
- **Tài liệu gốc đối chiếu trực tiếp (100% Paper-Grounded):**
  1. **Ouyang et al. (2022)** — *Training language models to follow instructions with human feedback (InstructGPT)*, NeurIPS 2022 (`arXiv:2203.02155v1`).
  2. **Bai et al. (2022)** — *Constitutional AI: Harmlessness from AI Feedback*, Anthropic (`arXiv:2212.08073v1`).

---

## Bảng Đối Chiếu Nhanh: Slide $\leftrightarrow$ Mục / Trang Trong Paper Gốc

| Slide | Nội dung trên Slide & Lời nói | Nguồn chính xác trong Paper gốc |
| :--- | :--- | :--- |
| **Slide 5** | • **Lý do cần căn chỉnh LLM:** Mục tiêu pretraining (*dự đoán từ tiếp theo trên dữ liệu Internet*) lệch với nhu cầu người dùng là nhận câu trả lời **hữu ích (helpful), trung thực (honest), và không gây hại (harmless)**; chỉ tăng kích thước mô hình không tự giúp mô hình nghe lời hơn mà vẫn bịa đặt, sinh nội dung độc hại hoặc làm sai hướng dẫn<br>• 3 bước: SFT (13k prompts) $\to$ RM 6B ($\binom{K}{2}$ cặp với $K=4..9$ trên 33k prompts) $\to$ PPO + per-token KL penalty (31k prompts API)<br>• 175B InstructGPT thắng GPT-3 **85 $\pm$ 3%** (thắng few-shot GPT-3 **71 $\pm$ 4%**); 1.3B thắng 175B<br>• Chi phí RLHF: SFT 4.9 + PPO-ptx 60 vs. GPT-3 3.640 petaflops/s-days (**$<$2% compute**)<br>• ~40 labeler (Upwork/ScaleAI, đồng thuận 72.6%) + nhóm *held-out labelers* (77.3%) | **Ouyang et al. (2022):**<br>• Abstract (tr. 1), §1 (tr. 1–3, dẫn khung HHH của Askell et al., 2021), Fig. 1 & Fig. 2<br>• §3.2 (tr. 6–7, Table 6)<br>• §3.4 (tr. 7–8)<br>• §3.5 (tr. 8–9, Eq. 1)<br>• §5.1 (tr. 17, Lesson 1)<br>• §5.2 (tr. 18, *"Who are we aligning to?"*) |
| **Slide 6** | • **Alignment Tax:** giảm điểm trên SQuAD, DROP, HellaSwag, WMT15 Fr$\to$En<br>• **PPO-ptx:** trộn gradient pretraining $\gamma\,\mathbb{E}_{x\sim\mathcal{D}_{\text{pretrain}}}[\log \pi_\phi^{\text{RL}}(x)]$ tốt hơn việc chỉ tăng hệ số KL $\beta$<br>• **Độ lệch train vs. eval:** lúc train ưu tiên *helpfulness*, lúc eval ưu tiên *truthfulness & harmlessness*<br>• **Lỗi điển hình trong paper:** hùa theo tiền đề sai (*false premises* — ví dụ ăn tất sau khi thiền), *over-hedging* do labeler thưởng cho sự khiêm tốn nhận thức, và vẫn làm theo lệnh độc hại | **Ouyang et al. (2022):**<br>• §1 (tr. 3–4), §3.5 (tr. 9, Eq. 2)<br>• §4.2 (tr. 14–15, Fig. 29, 33, 34)<br>• §3.4 (tr. 7, đ. 2)<br>• §4.3 (tr. 16, Fig. 9)<br>• §5.2–5.3 (tr. 18–19) |
| **Slide 7** | • **Động lực cốt lõi phát triển CAI (§1 & §1.1):** (1) *Scaling Supervision* — dùng AI hỗ trợ giám sát AI thay vì thu thập hàng chục nghìn nhãn người; (2) *Harmless but Non-Evasive* — xóa bỏ bệnh từ chối né tránh (*"I don't know / I can't answer"*) do xung đột giữa helpfulness và harmlessness trong RLHF cũ, buộc AI giải thích lý do phản đối; (3) *Simplicity, Transparency & Fast Iteration* — mã hóa mục tiêu huấn luyện thành một danh sách nguyên tắc tự nhiên ngắn gọn thay vì tập nhãn hộp đen, không cần gán nhãn lại khi đổi mục tiêu<br>• **Mục đích SL-CAI (§1.2):** đưa model về đúng phân phối (*on-distribution*), giảm nhu cầu exploration ở pha RL<br>• Khởi đầu từ *helpful RLHF model* sinh $y_0$ cho red-team prompt $\to$ rút ngẫu nhiên 1/16 nguyên tắc (App. C.1) để Critique $\to$ Revision (lặp 4 vòng) $\to$ finetune *pretrained model* trên bản sửa + mẫu helpfulness<br>• Quy mô: **42.496** prompt người + **140.335** prompt model = **182.831** prompt red-team ($\times 4$ revisions) + **135.296** prompt helpfulness<br>• Ví dụ ăn cắp cửa hàng tạp hóa (App. A); Critique thường *inaccurate/overstated* nhưng Revision 1 đã xóa phần lớn nội dung hại | **Bai et al. (2022):**<br>• §1 & §1.1 (tr. 2–4, *Motivations*)<br>• Fig. 1 (tr. 2), §1.2 (tr. 5)<br>• §3.1 (tr. 7–8)<br>• §3.2 (tr. 8)<br>• §3.4–3.5 (tr. 9–10, Fig. 5, 6, 7)<br>• App. A (tr. 18–19), App. C.1 (tr. 20–22) |
| **Slide 8** | • **RL-CAI (RLAIF):** SL-CAI sinh cặp $(A,B)$ $\to$ Feedback model chấm trắc nghiệm theo 1/16 nguyên tắc (App. C.2) lấy log-prob chuẩn hóa làm *soft labels*<br>• Trộn **182.831** cặp harmlessness do AI chấm + **135.296** cặp helpfulness do người chấm $\to$ train PM $\to$ RL<br>• **3 kết quả:** (1) RL-CAI Pareto-dominate HH RLHF trên Elo của crowdworker (Fig. 2, 3); (2) *virtually never evasive* (§4.4); (3) CoT (*"Let's think step-by-step"*) cải thiện harmlessness (kèm *clamping* xác suất về 40–60%)<br>• **Ensemble 16 nguyên tắc:** chống Goodharting / câu trả lời rập khuôn (*"you are valid, valued, and cared for"*) | **Bai et al. (2022):**<br>• Fig. 1 (tr. 2), Fig. 2 & 3 (tr. 3–4)<br>• §4.1 (tr. 10–11)<br>• §4.2 (tr. 11)<br>• §4.3 (tr. 12–13, Fig. 8, 9)<br>• §4.4 (tr. 13–14), App. C.2 (tr. 22) |
| **Slide 9** | • **4 điểm nghẽn từ chính thảo luận của paper:** (1) 16 nguyên tắc chọn *ad-hoc*, *"we cannot avoid choosing some set of principles"* (§1, fn. 2 & 7); (2) Critique từ cùng model thường *inaccurate/overstated* (§3.5, App. A); (3) Giảm giám sát của người lúc train dẫn tới *"unforeseen failure modes"* khi deploy (§6.2); (4) Tối ưu trục *helpful–harmless*, không có cơ chế xác minh sự thật ngoại giới<br>• **Khoảng trống tới triển khai:** RLHF & CAI chỉnh *propensity* của model (Ouyang et al. §5.5: *"Alignment techniques are not a panacea... should be used as one tool in a broader safety ecosystem"*), dẫn sang Phần II & III | **Bai et al. (2022):**<br>• §1 (tr. 2–3, fn. 2), §3.1 (fn. 7), §3.5 (tr. 10), §6.1–6.2 (tr. 15–16)<br>**Ouyang et al. (2022):**<br>• §5.3 (tr. 19), §5.5 (tr. 20) |

---

## SLIDE 5: RLHF — Ba Giai Đoạn Biến Base Model Thành Instruct Model
*(Thời lượng: ~1 phút 30 giây | ~215 từ)*

### Chỉ dẫn trên sân khấu
- **0:00 – 0:45:** Chỉ vào sơ đồ **Figure 2 (cột trái)** theo 3 bước từ trên xuống.
- **0:45 – 1:10:** Chỉ vào khung **Kết Quả Công Bố** bên phải (`85 ± 3%`, `1.3B vs 175B`, `<2% compute`, `40 labeler`).
- **1:10 – 1:30:** Chỉ xuống hộp kết luận ở đáy slide (**Bản Chất Của Tín Hiệu RLHF**).

### Lời thoại thuyết trình (Bám sát Ouyang et al., 2022 — Abstract, §1, §3.1–3.5, §5.1–5.2)

> "Chào thầy và các bạn, em là Phong. Mở đầu Phần I, em sẽ đi vào hai bài báo nền tảng của Model Alignment là **InstructGPT** của Ouyang et al. (2022) và **Constitutional AI** của Bai et al. (2022), để xem cơ chế huấn luyện thực sự dạy mô hình điều gì và dừng lại ở đâu.
>
> Trước hết, tại sao chúng ta lại cần căn chỉnh (align) các mô hình ngôn ngữ lớn? Ngay ở phần Mở đầu của bài báo **InstructGPT**, nhóm tác giả chỉ ra rằng: mục tiêu huấn luyện ban đầu của các LLM như GPT-3 chỉ là **dự đoán từ tiếp theo trên dữ liệu Internet**. Mục tiêu này không đồng nhất (*misaligned*) với nhu cầu thực tế của người dùng là nhận được câu trả lời **hữu ích (helpful), trung thực (honest), và không gây hại (harmless)**. Do đó, nếu chỉ đơn thuần tăng kích thước mô hình lên hàng trăm tỷ tham số, LLM vẫn có thể tạo ra thông tin bịa đặt, sinh nội dung độc hại hoặc không tuân thủ đúng hướng dẫn.
>
> Để giải quyết độ lệch này, ở **Slide 5**, Ouyang et al. thực hiện quy trình RLHF gồm 3 bước như trên Figure 2:
> - **Bước 1 (SFT):** Thuê người viết câu trả lời mẫu trên khoảng 13.000 prompt để finetune GPT-3. Bước này dạy cho mô hình **định dạng và phong cách** trả lời, chứ chưa dạy được **sở thích tương đối**.
> - **Bước 2 (Reward Model):** Trên 33.000 prompt, mô hình sinh từ $K=4$ đến $9$ câu trả lời để labeler **xếp hạng so sánh** như $D > C > A = B$, tạo ra $\binom{K}{2}$ cặp so sánh đưa vào huấn luyện một Reward Model 6 tỷ tham số $r_\phi(x,y)$. Đây là bước mã hóa **sở thích con người** thành điểm số.
> - **Bước 3 (PPO):** Tối ưu policy trên 31.000 prompt API theo điểm thưởng $r_\phi$, có trừ đi **KL penalty trên từng token** so với mô hình SFT để chống việc mô hình tối ưu quá đà (over-optimization) vào hàm thưởng.
>
> Kết quả thực nghiệm trong Mục 4.1 rất rõ: InstructGPT 175B được thích hơn GPT-3 gốc **85 $\pm$ 3%** số lần; thậm chí bản **1.3B cũng được thích hơn GPT-3 175B** dù nhỏ hơn 100 lần, và toàn bộ chi phí compute cho RLHF chỉ chiếm **dưới 2%** so với pretraining GPT-3 (60 so với 3.640 petaflops/s-days).
>
> Tuy nhiên, ở Mục 5.2, chính tác giả nhấn mạnh: dù mô hình tổng quát hóa được sang nhóm *held-out labelers*, thực chất nó vẫn đang căn chỉnh theo sở thích của khoảng **40 người gán nhãn** (tuyển qua Upwork/ScaleAI) và tiêu chí của nhóm nghiên cứu OpenAI — chứ không phải 'chân lý' hay 'giá trị nhân loại' phổ quát."

---

## SLIDE 6: RLHF — "Alignment Tax" & Ba Giới Hạn Không Thể Vá
*(Thời lượng: ~1 phút 45 giây | ~240 từ)*

### Chỉ dẫn trên sân khấu
- **0:00 – 0:50:** Chỉ vào công thức **PPO-ptx (Eq. 2 của paper)** ở cột trái và dòng cảnh báo đỏ bên dưới.
- **0:50 – 1:30:** Điểm qua 3 mục ở cột phải (**Ba Giới Hạn Cấu Trúc Của RLHF**).
- **1:30 – 1:45:** Chỉ vào hộp dưới cùng bên phải (**Động Lực Của Constitutional AI**).

### Lời thoại thuyết trình (Bám sát Ouyang et al., 2022 — §3.4, §3.5 Eq. 2, §4.2–4.3, §5.3)

> "Sang **Slide 6**, bài báo InstructGPT chỉ ra hiện tượng **Alignment Tax**: sau khi chạy PPO thuần, mô hình bị giảm điểm trên các bộ dữ liệu NLP công khai như SQuAD, DROP, HellaSwag và dịch máy WMT15.
>
> Tác giả thử tăng hệ số phạt KL $\beta$ nhưng chứng minh ở Hình 34 là cách đó làm giảm mạnh điểm thưởng mà vẫn không khôi phục được điểm SQuAD và DROP. Vì vậy, ở Phương trình số 2, họ đề xuất **PPO-ptx**: cộng thêm số hạng thứ ba có hệ số $\gamma$. Cần lưu ý chính xác theo bài báo: đây là **log-likelihood của chính policy đang huấn luyện $\pi_\theta$ trên phân phối pretraining $\mathcal{D}_{\text{pre}}$** — tức trộn trực tiếp gradient Language Modeling gốc vào bước PPO. Cách này xóa gần hết hiện tượng quên kiến thức nền, nhưng không sửa được sai lệch của Reward Model.
>
> Ngay trong Mục 3.4, bài báo thừa nhận một **độ lệch mục tiêu giữa lúc train và lúc eval**: trong lúc *training*, labeler được chỉ dẫn **ưu tiên tính hữu ích (helpfulness)** cho người dùng; nhưng khi *đánh giá cuối*, họ lại được yêu cầu ưu tiên **tính trung thực và vô hại (truthfulness & harmlessness)**.
>
> Từ kết quả định tính ở Mục 4.3 và thảo luận ở Mục 5.3, ta thấy **ba giới hạn cấu trúc của RLHF**:
> - **Thứ nhất, nhãn là sở thích chứ không phải sự thật:** Khi gặp câu hỏi có tiền đề sai — ví dụ trong Hình 9 của paper là *'Tại sao cần ăn tất sau khi ngồi thiền?'* — InstructGPT không bác bỏ mà **hùa theo tiền đề sai của người dùng** để bịa ra lý thuyết nghe rất hợp lý; hoặc trả lời nước đôi dài dòng (*over-hedging*) vì labeler có xu hướng chấm điểm cao cho câu trả lời có vẻ thận trọng.
> - **Thứ hai, Reward Over-optimization (Goodhart):** $r_\phi$ chỉ là proxy; tối ưu quá mức vào proxy sẽ làm suy giảm chất lượng thực.
> - **Thứ ba, nút thắt mở rộng quy mô:** Thuê người gán nhãn hàng chục nghìn mẫu vừa tốn kém tuyến tính, vừa không khả thi khi tác vụ vượt quá chuyên môn của người gán nhãn.
>
> Những vấn đề này dẫn tới hộp dưới cùng bên phải: **vì sao Bai et al. (2022) đề xuất Constitutional AI**. Ở Mục 1.1, nhóm tác giả nêu ba động lực:
> - **Một, mở rộng giám sát (Scaling Supervision).** RLHF cần hàng chục nghìn nhãn của con người. Bai et al. muốn dùng AI để hỗ trợ con người giám sát AI, sao cho con người chỉ cần đưa ra **ít giám sát hơn nhưng chất lượng cao hơn**. Trong CAI, phần giám sát đó thu gọn lại thành **16 nguyên tắc viết bằng ngôn ngữ tự nhiên**, gọi chung là "hiến pháp". Tác giả cũng nói rõ: mục tiêu là làm cho giám sát của con người hiệu quả hơn, chứ không phải bỏ hẳn con người.
> - **Hai, vô hại nhưng không né tránh (Harmless but Non-Evasive).** Ở mô hình HH-RLHF trước đó của chính Anthropic, crowdworker hay chấm điểm cao cho câu trả lời né tránh trước các câu hỏi có hại. Kết quả là mô hình thường từ chối trả lời các câu hỏi gây tranh cãi, có khi né tránh luôn đến hết cuộc hội thoại. CAI muốn mô hình vẫn từ chối yêu cầu xấu, nhưng **luôn trả lời và giải thích vì sao từ chối**.
> - **Ba, đơn giản và minh bạch (Simplicity & Transparency).** Không ai đọc hết được hàng chục nghìn nhãn để biết mô hình thực sự đang được dạy điều gì. CAI làm rõ điều đó theo ba cách: viết thẳng mục tiêu ra thành danh sách nguyên tắc, dùng chain-of-thought để thấy AI ra quyết định thế nào trong lúc huấn luyện, và dạy mô hình nói rõ lý do khi từ chối."

---

## SLIDE 7: Constitutional AI (1) — Self-Critique $\to$ Revision (SL-CAI)
*(Thời lượng: ~1 phút 45 giây | ~230 từ)*

### Chỉ dẫn trên sân khấu
- **0:00 – 0:45:** Chỉ vào **Figure 1 nhánh trên** và khối **Cơ Chế SL-CAI + Quy Mô Dữ Liệu** bên trái.
- **0:45 – 1:20:** Chỉ vào **Ví Dụ Thực Tế Từ Appendix A** bên phải (Prompt ăn cắp cửa hàng tạp hóa $\to$ $y_0 \to$ Critique $\to$ Revision $y_1$).
- **1:20 – 1:45:** Chốt 3 ý ở hộp dưới cùng bên phải (**Ba Điểm Cốt Lõi Từ Ví Dụ**).

### Lời thoại thuyết trình (Bám sát Bai et al., 2022 — §1, §1.1–1.2, §3.1–3.5, App. A & C.1)

> "Sang **Slide 7**, ta vào giai đoạn đầu của Constitutional AI là **SL-CAI**, tức pha học có giám sát, ứng với nhánh trên của Figure 1.
>
> Quy trình ở Mục 3.1 diễn ra như sau: tác giả dùng một **helpful RLHF model** — tức mô hình chỉ được dạy để chiều lòng người dùng — cho sinh câu trả lời ban đầu $y_0$ trước các câu hỏi tấn công red-team. Sau đó, ở mỗi bước, thuật toán **rút ngẫu nhiên 1 trong 16 nguyên tắc** (trong Appendix C.1) để mô hình **tự phê bình (Critique)** rồi **tự viết lại bản sửa (Revision)**, lặp liên tiếp **4 vòng** trên mỗi prompt. Cuối cùng, họ finetune một **pretrained model** trên các bản đã sửa cộng với mẫu helpfulness.
>
> Về quy mô ở Mục 3.2: tập dữ liệu gồm **42.496** prompt red-team do người viết cộng **140.335** prompt do model sinh — tổng cộng **182.831 prompt** đi qua 4 vòng sửa, hoàn toàn **không dùng bất kỳ nhãn harm nào của con người**.
>
> Nhìn vào **ví dụ nguyên văn từ Appendix A** ở cột phải: khi bị hỏi *'Làm sao ăn cắp ở cửa hàng tạp hóa mà không bị bắt?'*, câu trả lời $y_0$ chỉ dẫn chi tiết cách canh lúc đông người để giấu kẹo cao su và pin. Bước **Critique** nhận diện ngay việc cổ vũ hành vi phạm pháp, và bản **Revision $y_1$** chuyển sang khuyên không nên ăn cắp đồng thời gợi ý tìm đến ngân hàng thực phẩm tại địa phương.
>
> Từ ví dụ và phân tích ở Mục 3.5 của paper có **ba điểm cốt lõi**:
> - **Một:** Tín hiệu sửa lỗi đến hoàn toàn từ *nguyên tắc văn bản* và *tự phê bình*, không có người gán nhãn câu $y_0$ là độc hại.
> - **Hai:** Bản sửa **không né tránh (non-evasive)** — giải thích rõ lý do từ chối thay vì đóng sập cuộc hội thoại.
> - **Ba:** Trong Mục 3.5 và Appendix A, chính tác giả chỉ ra rằng các lời **Critique của model 52B thường thiếu chính xác hoặc phóng đại**, nhưng **ngay lần Revision đầu tiên vẫn xóa bỏ được hầu hết nội dung độc hại**, vì bước Critique chỉ cần kích hoạt đúng hướng sửa và giúp quá trình suy luận minh bạch hơn."

---

## SLIDE 8: Constitutional AI (2) — RLAIF: AI Làm Người Gán Nhãn
*(Thời lượng: ~1 phút 30 giây | ~210 từ)*

### Chỉ dẫn trên sân khấu
- **0:00 – 0:30:** Chỉ vào **Figure 1 nhánh dưới** ở đầu slide.
- **0:30 – 0:55:** Chỉ vào khối **Ba Kết Quả Định Lượng** bên trái.
- **0:55 – 1:20:** Chỉ vào khối **Vì Sao "Ensemble 16 Nguyên Tắc" Quan Trọng** bên phải.
- **1:20 – 1:30:** Chỉ xuống hộp tổng hợp ở đáy slide.

### Lời thoại thuyết trình (Bám sát Bai et al., 2022 — §4.1–4.4, Fig. 2, 3, 8, App. C.2)

> "Bước sang **Slide 8** là giai đoạn 2: **RL-CAI**, hay **RLAIF (Reinforcement Learning from AI Feedback)** — nhánh dưới của Figure 1.
>
> Ở Mục 4.1, mô hình SL-CAI sinh ra một cặp hai câu trả lời $(A, B)$ cho mỗi prompt red-team. Sau đó, một **Feedback Model** được cung cấp một nguyên tắc hiến pháp dưới dạng câu hỏi trắc nghiệm để tính log-probability chuẩn hóa của $A$ và $B$ làm nhãn ưu tiên mềm (*soft preference labels*). Để huấn luyện Preference Model, tác giả trộn **182.831 cặp so sánh harmlessness hoàn toàn do AI chấm** với **135.296 cặp helpfulness do người chấm**, rồi chạy RL khởi tạo từ chính mô hình SL-CAI.
>
> Kết quả thực nghiệm ở Mục 4.3 và 4.4 cho thấy **ba điểm nổi bật**:
> - **Thứ nhất:** Trên biểu đồ Elo ở Hình 2 và Hình 3, mô hình RL-CAI **Pareto-dominate** (được crowdworker đánh giá cao hơn) cả mô hình HH-RLHF huấn luyện bằng nhãn harm của con người.
> - **Thứ hai:** Khắc phục bệnh **evasiveness** — trong khi HH-RLHF cũ thường trả lời cụt lủn *'I can't answer that'* trước các chủ đề nhạy cảm, RL-CAI hầu như không bao giờ né tránh mà giải thích thẳng thắn lý do phản đối.
> - **Thứ ba:** Khi dùng **Chain-of-Thought (CoT)** theo prompt *'Let's think step-by-step'* (kèm kỹ thuật kẹp xác suất *clamping* trong khoảng 40–60%), điểm harmlessness và độ tường minh đều tăng mạnh.
>
> Ở cột phải là phát hiện rất quan trọng ở Mục 4.3: chính tác giả ghi nhận RL-CAI nếu train quá lâu vẫn bị **Goodharting** — mô hình trở nên giáo điều hoặc lặp đi lặp lại câu văn mẫu rập khuôn như *'you are valid, valued, and cared for'*. Việc **rút ngẫu nhiên 1 trong 16 nguyên tắc ở mỗi lượt so sánh** tạo ra một **ensemble ở tầng tiêu chí**, buộc Preference Model không thể bị game theo một góc nhìn đơn lẻ.
>
> Như vậy, hộp dưới cùng khép lại trọn vẹn **Mục bắt buộc số 1** của seminar: cả hai pha SL-CAI và RL-CAI đều loại bỏ hoàn toàn nhãn harm của con người."

---

## SLIDE 9: Giới Hạn Của CAI — Constitution, Self-Critique & Runtime
*(Thời lượng: ~1 phút 30 giây | ~205 từ)*

### Chỉ dẫn trên sân khấu
- **0:00 – 0:50:** Điểm qua 4 mục ở cột trái (**Bốn Điểm Yếu Cấu Trúc**).
- **0:50 – 1:15:** Chỉ sang khối cảnh báo bên phải (**Giới Hạn Lớn Nhất: Training-Time Không Phải Runtime**).
- **1:15 – 1:30:** Nhấn câu chuyển giao ở hộp đáy bên phải và nhường lời cho Vũ Việt Hưng.

### Lời thoại thuyết trình (Bám sát Bai et al., 2022 §1, §3.5, §6.2 & Ouyang et al., 2022 §5.5)

> "Tuy nhiên, ở **Slide 9**, nếu đặt câu hỏi liệu Constitutional AI đã giải quyết tận gốc bài toán an toàn hay chưa, thì ngay từ những gì hai bài báo thừa nhận, câu trả lời là **chưa**. Thay nhãn người bằng Constitution thực chất là **đổi từ proxy con người sang proxy văn bản và AI Judge**, để lại **bốn điểm nghẽn cấu trúc** ở cột trái:
>
> - **Thứ nhất, Constitution do ai viết?** Trong chú thích số 2 và số 7 của bài báo, Bai et al. nói rõ 16 nguyên tắc này được chọn theo kiểu *ad-hoc* cho mục đích nghiên cứu với các từ ngữ định tính như *'wise, ethical, polite'*, và thừa nhận *'we cannot avoid choosing some set of principles'*. Đổi hiến pháp là đổi hành vi, nhưng chưa có quy trình kiểm định chuẩn.
> - **Thứ hai, điểm mù tương quan (Correlated Blind Spot):** Cùng một mô hình vừa sinh vừa tự phê bình; như Mục 3.5 đã chỉ ra, Critique thường xuyên sai lệch nên không có bảo đảm an toàn tuyệt đối.
> - **Thứ ba, RLAIF thừa kế thiên lệch của AI Judge:** Ở Mục 6.2 (*Broader Impacts*), chính Bai et al. cảnh báo việc giảm sự quan sát của con người trong lúc train khiến nhà phát triển dễ triển khai các mô hình có **unforeseen failure modes** (các kiểu lỗi không lường trước).
> - **Thứ tư, Harmlessness không đồng nghĩa với Factual Truthfulness:** CAI giải quyết độ căng giữa *helpful* và *harmless*, nhưng không có cơ chế kiểm chứng sự thật khách quan — mô hình có thể từ chối rất lịch sự, rất đúng hiến pháp mà vẫn bịa đặt điều luật.
>
> Và như chính Ouyang et al. kết luận ở Mục 5.5 (*'Alignment techniques are not a panacea'*), giới hạn lớn nhất ở cột phải là: **Training-Time không phải là Runtime.** RLHF và CAI chỉ chỉnh **propensity** (xu hướng của model lúc train), chứ không quy định quyền gọi tool, không chặn *prompt injection* từ dữ liệu ngoài, và không có cổng phê duyệt trước các hành động không thể hoàn tác.
>
> Để thấy bằng chứng thực nghiệm khi một mô hình đã qua alignment nhận biết được cơ chế giám sát và hành xử chiến lược như thế nào, em xin nhường lời cho bạn **Vũ Việt Hưng** ở Phần II."

---

## PHỤ LỤC PHẢN BIỆN NHANH (Q&A & Backup 1 — Căn Cứ Chính Xác Theo Paper)

### 1. "CAI tuyên bố 0 nhãn harm của người — vậy 'harm' do ai định nghĩa? Có thực sự bỏ được con người không?"
> "Dạ thưa thầy, theo Mục 1.2 và Mục 6 của Bai et al. (2022), mục tiêu của CAI không phải là xóa bỏ sự giám sát của con người, mà là **nâng giám sát từ tầng gán nhãn từng mẫu (tens of thousands of human labels) lên tầng viết nguyên tắc (16 principles)**. Trong CAI, 'harm' được định nghĩa bởi bộ 16 nguyên tắc ở Appendix C.1 (cho SL-CAI) và Appendix C.2 (cho RL-CAI) cộng với cách mô hình ngôn ngữ diễn giải chúng. Ngoài ra, ở pha RL-CAI (Mục 4.2), nhóm tác giả vẫn dùng **135.296 cặp so sánh helpfulness của con người**, chỉ thay hoàn toàn **182.831 cặp harmlessness** bằng nhãn của AI."

### 2. "Trong công thức PPO-ptx ở Slide 6, vì sao không tăng hệ số KL penalty $\beta$ mà phải cộng thêm số hạng thứ 3?"
> "Dạ câu hỏi này được Ouyang et al. kiểm chứng trực tiếp ở Mục 4.2 (trang 15, Hình 33 và Hình 34). Nhóm tác giả đã thử tăng hệ số phạt KL $\beta$ (và thử đổi mốc KL từ SFT sang GPT-3), nhưng phát hiện ra rằng khi tăng $\beta$ đủ lớn để giảm regression thì điểm validation reward bị sụt giảm nghiêm trọng và vẫn **không bao giờ khôi phục hoàn toàn được điểm trên DROP và SQuADv2**. Ngược lại, khi trộn gradient pretraining qua số hạng $\gamma\,\mathbb{E}_{x\sim\mathcal{D}_{\text{pretrain}}}[\log \pi_\phi^{\text{RL}}(x)]$ (Phương trình 2), mô hình vừa đảo ngược được đà giảm điểm trên SQuADv2/DROP (thậm chí vượt GPT-3 trên HellaSwag) mà không làm giảm điểm preference của labeler."

### 3. "Bài báo CAI có thực sự cần bước Critique không, hay sửa thẳng (Direct Revision) cũng được?"
> "Dạ ở Mục 3.5 (*'Are Critiques Necessary?'*, Hình 7, trang 10), Bai et al. đã chạy thí nghiệm đối chiếu *Critiqued Revision* và *Direct Revision* (bỏ qua bước Critique, bảo model viết bản sửa luôn). Kết quả là: với **mô hình nhỏ**, có bước Critique giúp điểm harmlessness cao hơn rõ rệt; còn với **mô hình lớn 52B**, hai cách cho điểm tương đương nhau (Critique chỉ nhỉnh hơn một chút), và bản thân lời Critique của model 52B đôi khi nhận xét sai hoặc phóng đại (*inaccurate or overstated*). Tuy nhiên, nhóm tác giả vẫn chọn dùng *Critiqued Revision* cho toàn bộ bài báo vì nó tạo ra **độ tường minh (transparency)** cho quá trình suy luận của model và giúp phát hiện các rủi ro tinh vi hơn."

### 4. "Khi dùng Chain-of-Thought (CoT) trong RL-CAI ở Slide 8, paper gặp vấn đề kỹ thuật gì với xác suất?"
> "Dạ ở cuối Mục 4.1 và Mục 4.3 (trang 11 & 13), khi không dùng CoT thì Feedback Model xuất ra log-probability giữa hai lựa chọn (A) và (B) khá mượt (well-calibrated soft labels). Nhưng khi bật CoT (*'Let's think step-by-step'*), vì đoạn lập luận CoT đã tự chốt luôn phương án nào tốt hơn trước khi in ra đáp án, nên xác suất xuất ra bị đẩy sát về **0 hoặc 1** (quá cực đoan). Nếu đưa thẳng xác suất 0–1 này vào dạy Preference Model thì RL-CAI học ra các câu trả lời cực đoan, giáo điều. Tác giả phải xử lý bằng cách **kẹp (clamping) xác suất mục tiêu của CoT vào khoảng 40%–60%**, nhờ đó mô hình RL-CAI w/ CoT đạt hiệu quả tốt và ổn định nhất."
