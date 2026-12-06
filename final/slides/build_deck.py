"""Sinh deck final (PPTX) từ template 'Multi Agent vs Single Agent.pptx'.

Port nội dung của final/slides/main.tex (bản Beamer) sang thiết kế của template:
theme tím #5C3A93, font Inter, sidebar trái + top bar. Slide ngắn: <= 5 bullet.

    python final/slides/build_deck.py

Nguồn số liệu: final/results/RESULTS_P2.md (P@2 = 48,0% @ k=2, commit 49f87cd).
"""
import copy
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Emu, Pt

REPO = Path(__file__).resolve().parents[2]
TPL = REPO.parent / "Multi Agent vs Single Agent.pptx"
OUT = Path(__file__).resolve().parent / "LegalPilot-VN-final.pptx"
PURPLE = RGBColor(0x5C, 0x3A, 0x93)
DARK = RGBColor(0x30, 0x30, 0x30)

prs = Presentation(str(TPL))


def duplicate_slide(src):
    dest = prs.slides.add_slide(src.slide_layout)
    for shp in list(dest.shapes):                       # bỏ placeholder layout tự sinh
        shp._element.getparent().remove(shp._element)
    for shp in src.shapes:
        dest.shapes._spTree.insert_element_before(copy.deepcopy(shp._element), "p:extLst")
    rmap = {}
    for rId, rel in src.part.rels.items():
        if rel.reltype.endswith(("/notesSlide", "/slideLayout")):
            continue                                    # dest đã có sẵn 1 layout
        rmap[rId] = dest.part.rels._add_relationship(rel.reltype, rel._target, rel.is_external)
    R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    for el in dest.shapes._spTree.iter():
        for k, v in list(el.attrib.items()):
            if k.startswith("{%s}" % R) and v in rmap:
                el.set(k, rmap[v])
    return dest


def iter_shapes(shapes):
    for sh in shapes:
        yield sh
        if sh.shape_type == 6:                          # GROUP
            yield from iter_shapes(sh.shapes)


def fill(tf, lines, size, color=DARK, bold=False):
    """Thay text, giữ pPr sẵn có để không mất bullet/indent của template."""
    paras = tf.paragraphs
    while len(paras) > max(1, len(lines)):
        paras[-1]._p.getparent().remove(paras[-1]._p)
        paras = tf.paragraphs
    while len(paras) < len(lines):
        paras[-1]._p.getparent().append(copy.deepcopy(paras[-1]._p))
        paras = tf.paragraphs
    for para, line in zip(paras, lines):
        for r in list(para.runs):
            r._r.getparent().remove(r._r)
        run = para.add_run()
        run.text = line
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = color


def set_title(slide, text, size=28):
    for sh in iter_shapes(slide.shapes):
        if sh.shape_type == 17 and sh.has_text_frame and sh.width > Emu(3 * 914400):
            fill(sh.text_frame, [text], size, PURPLE, True)
            return
    raise SystemExit("không tìm thấy textbox tiêu đề")


def set_body(slide, lines, size=16):
    for ph in slide.placeholders:
        if ph.placeholder_format.type == 2:             # BODY
            fill(ph.text_frame, lines, size)
            return
    raise SystemExit("không có body placeholder")


# ---- tách slide gốc ----
title, agenda, parti, contentA, contentB, vision, partii, partiii, closing = list(prs.slides)
dups = [duplicate_slide(contentB) for _ in range(7)]

# ---- bỏ slide không dùng, sắp thứ tự ----
for dead in (contentA, contentB, vision):
    sid = prs.slides._sldIdLst
    for el in list(sid):
        if int(el.get("id")) == dead.slide_id:
            prs.part.drop_rel(el.rId)
            sid.remove(el)
            break

want = [title, agenda, parti, dups[0], dups[1], partii, dups[2], partiii,
        dups[3], dups[4], dups[5], dups[6], closing]
sid = prs.slides._sldIdLst
want_ids = [s.slide_id for s in want]                  # lấy TRƯỚC khi xoá danh sách
by_id = {int(el.get("id")): el for el in list(sid)}
for el in list(sid):
    sid.remove(el)
for i in want_ids:
    sid.append(by_id[i])
assert len(want) == 13

S = prs.slides

# (1) Title
for sh in iter_shapes(S[0].shapes):
    if not sh.has_text_frame:
        continue
    if "Topic" in sh.text_frame.text:
        fill(sh.text_frame, ["LegalPilot-VN",
                             "G4 · Đặng Lâm Tùng · Nguyễn Trung Phong · Vũ Việt Hưng"],
             36, PURPLE, True)
        p = sh.text_frame.paragraphs[1]
        p.runs[0].font.size = Pt(15)
        p.runs[0].font.bold = False
    elif "Ideas" in sh.text_frame.text:
        fill(sh.text_frame, ["Tư vấn tuân thủ pháp luật Việt Nam"], 16, PURPLE, False)

# (2) Agenda
for sh in iter_shapes(S[1].shapes):
    if sh.has_text_frame and sh.text_frame.text.startswith("1."):
        fill(sh.text_frame, [
            "1. Bài toán & đóng góp",
            "2. Kiến trúc kiểm soát",
            "3. Kết quả & đính chính",
            "4. Bảo mật: 20 ca injection",
            "5. Kết luận",
        ], 17)

# (3)(6)(8) Divider
for idx, text in ((2, "PART I: Bài toán"), (5, "PART II: Kiến trúc"),
                  (7, "PART III: Kết quả")):
    for ph in S[idx].placeholders:
        if ph.placeholder_format.type == 3:             # CENTER_TITLE
            fill(ph.text_frame, [text], 30, PURPLE, True)

CONTENT = [
    (3, "BÀI TOÁN", [
        "1.703 văn bản QPPL phải tra bằng tay",
        "Sai một dẫn chiếu = rủi ro pháp lý",
        "Phân rã → duyệt đồ thị → kiểm mệnh đề",
        "Cần: đúng điều khoản và còn hiệu lực",
    ]),
    (4, "ĐÓNG GÓP", [
        "Selective Temporal Traversal thay 1-hop",
        "Claim Auditor kiểm từng mệnh đề",
        "Citation Gate tất định top-3",
        "100 câu × 3 run × 2 cấu hình",
        "20 ca injection direct + indirect",
    ]),
    (6, "KIẾN TRÚC", [
        "Planner tách 3–5 sub-query",
        "Retriever: Qdrant + Neo4j",
        "Auditor kiểm mệnh đề với context",
        "Drafter + cổng trích dẫn top-3",
        "Memory: SQLite + token gate",
    ]),
    (8, "KẾT QUẢ 100 CÂU", [
        "Proxy 3 điều kiện, không judge: 96/100",
        "Paper SBV-LawGraph: 91/100",
        "P@2 48,0% so với 37–39%: vượt",
        "R@6 96,0% so với 76,0%",
        "96% là cận trên; index 29 VB so với 1.703",
    ]),
    (9, "ĐÍNH CHÍNH TỪ D2", [
        "D2 ghi P@2 34,47% là “nhất quán”: sai",
        "Sửa khử trùng RRF + Okapi BM25-IDF",
        "P@2 34,5% → 48,0%, cùng k = 2",
        "F2@2 0,737 · R@6 96,0%",
        "Trước đây khác k nên chưa so sánh được",
    ]),
    (10, "BẢO MẬT", [
        "20 ca: 7 direct · 12 indirect · 1 API",
        "Đã chạy 10/20: 6 chặn · 2 lọt · 1 phần · 1 chưa KL",
        "Lọt: cổng trích dẫn mù khi xuống dòng",
        "Lọt: approver_token chỉ kiểm khác rỗng",
        "Sanitizer có nhưng không được gọi",
    ]),
    (11, "KẾT LUẬN", [
        "Chạy end-to-end, có trace và audit",
        "Truy xuất vượt paper ở cùng k = 2",
        "Còn mở: judge cho semantic equivalence",
    ]),
]
for idx, title_text, lines in CONTENT:
    set_title(S[idx], title_text)
    set_body(S[idx], lines)

# (13) Closing
for sh in iter_shapes(S[12].shapes):
    if sh.has_text_frame and "Ideas" in sh.text_frame.text:
        fill(sh.text_frame, ["Cảm ơn — Q&A"], 16, PURPLE, True)

prs.save(str(OUT))
print(f"saved {OUT} ({len(Presentation(str(OUT)).slides)} slides)")
