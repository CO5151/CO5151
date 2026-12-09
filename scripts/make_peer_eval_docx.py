#!/usr/bin/env python3
"""Tạo bảng Đánh giá nội bộ cá nhân (Mục 6 biểu mẫu final) dạng DOCX thật."""
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt, RGBColor

OUT = "/Users/tungdl/Documents/CO5151/G4_Submission/G4-Peer-Evaluation-DangLamTung.docx"

doc = Document()

# Khổ ngang A4 cho bảng rộng
sec = doc.sections[0]
sec.orientation = WD_ORIENT.LANDSCAPE
sec.page_width, sec.page_height = sec.page_height, sec.page_width
sec.left_margin = sec.right_margin = Cm(1.5)
sec.top_margin = sec.bottom_margin = Cm(1.5)

style = doc.styles["Normal"]
style.font.name = "Times New Roman"
style.font.size = Pt(11)

# ---------- Tiêu đề ----------
h = doc.add_paragraph()
h.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = h.add_run("CO5151 · HK261 — ĐÁNH GIÁ NỘI BỘ CÁ NHÂN")
r.bold = True
r.font.size = Pt(15)

sub = doc.add_paragraph()
sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
s = sub.add_run("Nhóm G4 · LegalPilot-VN (Application Track: AT1–AT4) · Biểu mẫu Mục 6")
s.italic = True
s.font.size = Pt(11)
s.font.color.rgb = RGBColor(0x44, 0x44, 0x44)

# ---------- Thông tin người đánh giá ----------
info = doc.add_paragraph()
info.paragraph_format.space_before = Pt(6)
for label, value in [("Người đánh giá: ", "Đặng Lâm Tùng"),
                     ("Nhóm: ", "G4"),
                     ("Ngày: ", "06/12/2026")]:
    rb = info.add_run(label)
    rb.bold = True
    info.add_run(value + "     ")

doc.add_paragraph()

# ---------- Bảng ----------
HEADERS = ["Thành viên\n(gồm bản thân)", "Tỷ lệ\nđóng góp", "Tin cậy\n(1–5)",
           "Kỹ thuật\n(1–5)", "Hợp tác\n(1–5)", "Một bằng chứng cụ thể"]

ROWS = [
    ("Đặng Lâm Tùng", "35%", "4", "5", "5",
     "Thiết kế Orchestrator và cổng trích dẫn (answer_gate.py); tách model Drafter "
     "(deepseek-chat) vs Auditor (gemini-3.5-flash-lite); xây harness 1.200 task-run "
     "+ LLM judge (eval_parallel.py, judge_runs.py); Excel/JSON kiểm chứng; viết báo "
     "cáo D3 và slides (b40ace3, 94f369a)."),
    ("Nguyễn Trung Phong", "33%", "4", "5", "5",
     "Pipeline nạp Neo4j/Qdrant; thu thập kho 1.627 văn bản SBV (PR #73); ranh giới "
     "hành động C0–C4 (action_gateway.py, input_rail.py, escalation.py — PR #91, "
     "71/71 unit test đạt); đóng gói D4 (PR #93)."),
    ("Vũ Việt Hưng", "32%", "4", "5", "5",
     "ClaimAuditorAgent; bộ kiểm thử chẩn đoán 100 câu và ca tổng hợp "
     "(benchmark_claim_auditor.py — PR #86); threat model và phân tích lỗi "
     "(PR #92, #94)."),
]

table = doc.add_table(rows=1, cols=len(HEADERS))
table.style = "Table Grid"
table.alignment = WD_TABLE_ALIGNMENT.CENTER
table.autofit = False

WIDTHS = [Cm(3.5), Cm(2.0), Cm(1.8), Cm(1.9), Cm(1.8), Cm(15.4)]

hdr = table.rows[0].cells
for i, text in enumerate(HEADERS):
    hdr[i].text = ""
    p = hdr[i].paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(text)
    run.bold = True
    run.font.size = Pt(10)

for row_data in ROWS:
    cells = table.add_row().cells
    for i, val in enumerate(row_data):
        cells[i].text = ""
        p = cells[i].paragraphs[0]
        if i in (1, 2, 3, 4):
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(val)
        run.font.size = Pt(10)
        if i == 0:
            run.bold = True

# Dòng tổng
total_cells = table.add_row().cells
merged = total_cells[0].merge(total_cells[4])
merged.text = ""
tp = merged.paragraphs[0]
tp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
tr = tp.add_run("Tổng tỷ lệ đóng góp của nhóm: ")
tr.bold = True
tr.font.size = Pt(10)
total_cells[5].text = ""
vr = total_cells[5].paragraphs[0].add_run("100%")
vr.bold = True
vr.font.size = Pt(10)

# ép cứng độ rộng cột (python-docx cần set cả grid và từng cell)
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

tblPr = table._tbl.tblPr
layout = OxmlElement("w:tblLayout")
layout.set(qn("w:type"), "fixed")
tblPr.append(layout)

for i, col in enumerate(table.columns):
    col.width = WIDTHS[i]
for row in table.rows:
    for i, cell in enumerate(row.cells):
        if i < len(WIDTHS):
            cell.width = WIDTHS[i]

# ---------- Ghi chú thang điểm ----------
note = doc.add_paragraph()
note.paragraph_format.space_before = Pt(10)
nr = note.add_run(
    "Thang điểm: 1 = rất hạn chế; 3 = đáp ứng vai trò; 5 = đóng góp nổi bật có bằng chứng. "
    "Đánh giá này được gửi riêng trực tiếp tới giảng viên, không CC các thành viên khác, "
    "và kết hợp với bằng chứng công việc cùng phần hỏi đáp; không tự động chuyển thành hệ số điểm."
)
nr.italic = True
nr.font.size = Pt(9)
nr.font.color.rgb = RGBColor(0x55, 0x55, 0x55)

doc.save(OUT)
print("Saved:", OUT)
