"""Render docs/phase2-technical-report.md to PDF with ReportLab.

Usage (reportlab is not a project dependency):
  uv run --no-project --python 3.11 --with reportlab --with matplotlib \\
    python docs/build_report_pdf.py docs/phase2-technical-report.md docs/phase2-technical-report.pdf .
"""
import re
import sys
from pathlib import Path

import matplotlib
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, ListFlowable, ListItem, Paragraph, Preformatted,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

SRC, OUT, ROOT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
FONT_DIR = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
pdfmetrics.registerFont(TTFont("DV", FONT_DIR / "DejaVuSans.ttf"))
pdfmetrics.registerFont(TTFont("DV-B", FONT_DIR / "DejaVuSans-Bold.ttf"))
pdfmetrics.registerFont(TTFont("DV-I", FONT_DIR / "DejaVuSans-Oblique.ttf"))
pdfmetrics.registerFont(TTFont("DV-BI", FONT_DIR / "DejaVuSans-BoldOblique.ttf"))
pdfmetrics.registerFont(TTFont("DVM", FONT_DIR / "DejaVuSansMono.ttf"))
from reportlab.pdfbase.pdfmetrics import registerFontFamily  # noqa: E402
registerFontFamily("DV", normal="DV", bold="DV-B", italic="DV-I", boldItalic="DV-BI")

INK, MUTED, RULE, ACCENT, SHADE = colors.HexColor("#0b0b0b"), colors.HexColor("#52514e"), \
    colors.HexColor("#d9d8d4"), colors.HexColor("#2a78d6"), colors.HexColor("#f3f2ef")
BODY = ParagraphStyle("body", fontName="DV", fontSize=9, leading=12.6, textColor=INK, alignment=TA_LEFT, spaceAfter=5)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=7.4, leading=9.4, spaceAfter=0)
SMALL_B = ParagraphStyle("smallb", parent=SMALL, fontName="DV-B")
H1 = ParagraphStyle("h1", parent=BODY, fontName="DV-B", fontSize=17, leading=21, spaceAfter=6)
H2 = ParagraphStyle("h2", parent=BODY, fontName="DV-B", fontSize=12.5, leading=16, spaceBefore=12, spaceAfter=5,
                    textColor=ACCENT)
H3 = ParagraphStyle("h3", parent=BODY, fontName="DV-B", fontSize=10, leading=13, spaceBefore=8, spaceAfter=4)
QUOTE = ParagraphStyle("quote", parent=BODY, fontSize=8.6, leading=12, textColor=INK)
CAPTION = ParagraphStyle("cap", parent=BODY, fontSize=7.6, leading=10, textColor=MUTED, spaceBefore=2, spaceAfter=8)
CODE = ParagraphStyle("code", fontName="DVM", fontSize=7.5, leading=9.5, textColor=INK)

FIGURES = {
    "### 6.4": ("evaluator_agreement.png", "Figure 1. Task pass/fail agreement of the vHIL evaluator with the base "
                "paper's Wokwi verdicts, leave-one-model-out (results/evaluator_agreement.json)."),
    "### 8.1": ("e2_wokwi_vs_vhil.png", "Figure 2. pass@1 on the 100-task test split for the base paper's released "
                "programs: released Wokwi verdicts vs re-scoring with vHIL (results/e2/e2_base_paper.csv)."),
}


def inline(text: str) -> str:
    parts = re.split(r"(`[^`]+`)", text)
    out = []
    for part in parts:
        if part.startswith("`") and part.endswith("`") and len(part) > 1:
            code = part[1:-1].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            out.append(f'<font face="DVM" size="8">{code}</font>')
            continue
        part = part.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        part = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<link href="\2" color="#2a78d6">\1</link>', part)
        part = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", part)
        part = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", part)
        out.append(part)
    return "".join(out)


def make_table(lines):
    rows = [[c.strip() for c in l.strip().strip("|").split("|")] for l in lines]
    header, body = rows[0], [r for r in rows[2:]]
    ncol = len(header)
    width = A4[0] - 36 * mm
    plain = lambda c: re.sub(r"[*`]", "", c)
    lengths = [min(max(len(plain(r[i])) if i < len(r) else 0 for r in [header] + body), 60) for i in range(ncol)]
    # Each column is at least as wide as its longest word (bold header font is wider).
    floor = [max(max((len(w) for r in body if i < len(r) for w in plain(r[i]).split()), default=1) * 4.4,
                 max(len(w) for w in plain(header[i]).split() or ["x"]) * 4.9) + 8 for i in range(ncol)]
    widths = [width * l / sum(lengths) for l in lengths]
    for _ in range(10):
        fixed = [i for i in range(ncol) if widths[i] < floor[i]]
        if not fixed:
            break
        for i in fixed:
            widths[i] = floor[i]
        free = [i for i in range(ncol) if i not in fixed and widths[i] > floor[i]]
        excess = sum(widths) - width
        share = sum(lengths[i] for i in free) or 1
        for i in free:
            widths[i] -= excess * lengths[i] / share
    data = [[Paragraph(inline(c), SMALL_B) for c in header]]
    data += [[Paragraph(inline(r[i]) if i < len(r) else "", SMALL) for i in range(ncol)] for r in body]
    t = Table(data, colWidths=widths, repeatRows=1)
    style = [
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK), ("LINEBELOW", (0, 1), (-1, -1), 0.3, RULE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
    ]
    for i in range(1, len(data)):
        if i % 2 == 0:
            style.append(("BACKGROUND", (0, i), (-1, i), SHADE))
    t.setStyle(TableStyle(style))
    return t


def figure(name, caption):
    path = ROOT / "results" / "figures" / name
    img = Image(str(path))
    w = 120 * mm
    img.drawHeight, img.drawWidth = img.drawHeight * w / img.drawWidth, w
    return KeepTogether([Spacer(1, 4), img, Paragraph(caption, CAPTION)])


def build():
    lines = SRC.read_text(encoding="utf-8").splitlines()
    story, i, pending_figure = [], 0, None
    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            block = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                block.append(lines[i]); i += 1
            story.append(Preformatted("\n".join(block), CODE))
            i += 1
            continue
        if line.startswith("|"):
            block = []
            while i < len(lines) and lines[i].startswith("|"):
                block.append(lines[i]); i += 1
            story += [make_table(block), Spacer(1, 6)]
            continue
        if line.startswith(">"):
            block = []
            while i < len(lines) and lines[i].startswith(">"):
                block.append(lines[i].lstrip(">").strip()); i += 1
            box = Table([[Paragraph(inline(" ".join(block)), QUOTE)]], colWidths=[A4[0] - 36 * mm])
            box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SHADE), ("LINEBEFORE", (0, 0), (0, -1), 2.5, ACCENT),
                                     ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 6),
                                     ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
            story += [box, Spacer(1, 6)]
            continue
        bullet = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)", line)
        if bullet:
            items, numbered = [], bullet.group(2)[0].isdigit()
            while i < len(lines):
                m = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)", lines[i])
                if m:
                    items.append(m.group(3)); i += 1
                elif lines[i].startswith("  ") and lines[i].strip() and items:
                    items[-1] += " " + lines[i].strip(); i += 1
                else:
                    break
            extra = {"bulletType": "1", "start": 1} if numbered else {"bulletType": "bullet", "start": "•"}
            story.append(ListFlowable([ListItem(Paragraph(inline(t), BODY), leftIndent=12) for t in items],
                                      bulletFontName="DV", bulletFontSize=8, leftIndent=14, bulletColor=MUTED, **extra))
            continue
        if line.startswith("#"):
            if pending_figure:
                story.append(figure(*pending_figure)); pending_figure = None
            level = len(line) - len(line.lstrip("#"))
            text = inline(line.lstrip("#").strip())
            story.append(Paragraph(text, {1: H1, 2: H2}.get(level, H3)))
            for key, fig in FIGURES.items():
                if line.startswith(key):
                    pending_figure = fig
            i += 1
            continue
        if line.strip() == "---":
            i += 1
            continue
        if not line.strip():
            i += 1
            continue
        para = [line.strip()]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r"^(#|\||>|```|---|\s*([-*]|\d+\.)\s)", lines[i]):
            para.append(lines[i].strip()); i += 1
        story.append(Paragraph(inline(" ".join(para)), BODY))
    if pending_figure:
        story.append(figure(*pending_figure))
    return story


def on_page(canvas, doc):
    canvas.saveState()
    canvas.setFont("DV", 7)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 10 * mm, "SimLoop Phase 2 — technical report (internal reference, not for submission)")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"{doc.page}")
    canvas.restoreState()


doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                        bottomMargin=18 * mm, title="SimLoop Phase 2 — Technical Report",
                        author="Project G2-02", subject="Internal reference")
doc.build(build(), onFirstPage=on_page, onLaterPages=on_page)
print("wrote", OUT)
