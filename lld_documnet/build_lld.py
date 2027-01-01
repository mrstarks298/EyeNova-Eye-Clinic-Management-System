"""Rebuild the Word and PDF copies from the Markdown LLD. Needs python-docx and reportlab."""
import re, sys
from pathlib import Path
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.text import WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import BaseDocTemplate, Frame, Image, KeepTogether, PageBreak, PageTemplate, Paragraph, Preformatted, Spacer, Table
from reportlab.platypus.tableofcontents import TableOfContents

STEM = Path(__file__).with_name("EyeNova_Low_Level_Design_Final_Draft")


VERSION = "Version 1.6 • 31 December 2026"
AUTHOR = "Document author: Saurabh Agrahari"


def blocks(text):
    lines = text.splitlines()
    i = next(n for n, line in enumerate(lines) if line.startswith("## "))
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif line.startswith("```"):
            end = next(n for n in range(i + 1, len(lines)) if lines[n].startswith("```"))
            yield "code", "\n".join(lines[i + 1:end])
            i = end + 1
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            yield "table", rows
        elif line.startswith("#"):
            marks, title = line.split(" ", 1)
            yield len(marks) - 1, title
            i += 1
        elif line.startswith("**SS-"):
            yield "table", [[plain(line)], ["Insert the supplied application screenshot here."]]
            i += 1
        elif line.startswith("!["):
            caption, path = re.fullmatch(r"!\[(.*)\]\((.*)\)", line).groups()
            yield "image", (str(STEM.parent / path), caption)
            i += 1
        elif line.startswith("- "):
            yield "bullet", line[2:]
            i += 1
        else:
            yield "text", line
            i += 1


# The size of a screenshot on the page, in points: as wide as the text, but not over half a page.
def picture_size(path):
    width, height = ImageReader(path).getSize()
    scale = min((A4[0] - 2 * inch) / width, 5.2 * inch / height)
    return width * scale, height * scale


def plain(s):
    return s.replace("**", "")


def build_docx(items):
    doc = Document(str(STEM) + ".docx")
    body = doc.element.body
    # Keep the cover: everything before the old contents page or first heading.
    cut = None
    for el in list(body):
        if el.tag == qn("w:sectPr"):
            continue
        text = "".join(t.text or "" for t in el.iter(qn("w:t")))
        if cut is None and (text == "Table of Contents" or text.startswith("1. Introduction")):
            cut = True
        if cut:
            body.remove(el)
    last = doc.paragraphs[-1]
    if not last._p.findall(".//" + qn("w:br")):
        doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    for p in doc.paragraphs:  # refresh the version and author on the kept cover
        if "December 2026" in p.text:
            p.text = VERSION
        elif p.text.startswith(("Prepared by", "Document author")):
            p.text = AUTHOR

    doc.add_paragraph().add_run("Table of Contents").bold = True
    for kind, value in items:
        if kind in (1, 2):
            entry = doc.add_paragraph(value)
            entry.paragraph_format.space_after = 0
            entry.paragraph_format.left_indent = (kind - 1) * 228600
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    for kind, value in items:
        if isinstance(kind, int):
            if value.endswith("Document History"):
                doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
            doc.add_heading(value, level=kind)
        elif kind == "table":
            table = doc.add_table(rows=len(value), cols=len(value[0]), style="Table Grid")
            for r, row in enumerate(value):
                for c, cell in enumerate(row[:len(value[0])]):
                    run = table.cell(r, c).paragraphs[0].add_run(plain(cell))
                    run.font.size = 101600
                    run.bold = r == 0
            header = OxmlElement("w:tblHeader")
            table.rows[0]._tr.get_or_add_trPr().append(header)
            doc.add_paragraph()
        elif kind == "code":
            run = doc.add_paragraph().add_run(value)
            run.font.name, run.font.size = "Courier New", 114300
        elif kind == "image":
            path, caption = value
            width, height = picture_size(path)
            doc.add_picture(path, width=Inches(width / inch), height=Inches(height / inch))
            doc.add_paragraph().add_run(caption).italic = True
        elif kind == "bullet":
            doc.add_paragraph(plain(value), style="List Bullet")
        else:
            doc.add_paragraph(plain(value))
    doc.save(str(STEM) + ".docx")


class Report(BaseDocTemplate):
    def afterFlowable(self, flowable):
        level = getattr(flowable, "toc_level", None)
        if level is not None:
            self.notify("TOCEntry", (level, flowable.getPlainText(), self.page))


def build_pdf(items):
    fonts = "/usr/share/fonts/truetype/dejavu/"
    for name, file in (("Body", "DejaVuSans"), ("Bold", "DejaVuSans-Bold"), ("Mono", "DejaVuSansMono")):
        pdfmetrics.registerFont(TTFont(name, fonts + file + ".ttf"))
    pdfmetrics.registerFontFamily("Body", normal="Body", bold="Bold", italic="Body", boldItalic="Bold")
    blue = colors.HexColor("#2E5E9E")
    body = ParagraphStyle("body", fontName="Body", fontSize=9, leading=13, spaceAfter=6)
    cell = ParagraphStyle("cell", parent=body, fontSize=7, leading=9, spaceAfter=0)
    heads = {n: ParagraphStyle(f"h{n}", parent=body, fontName="Bold", textColor=blue,
                               fontSize=size, leading=size * 1.3, spaceBefore=8, keepWithNext=True)
             for n, size in ((1, 14), (2, 12), (3, 10))}
    code = ParagraphStyle("code", fontName="Mono", fontSize=7.5, leading=10, spaceAfter=8)

    def para(s, style):
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(s))
        return Paragraph(s, style)

    toc = TableOfContents()
    toc.levelStyles = [ParagraphStyle("t1", parent=body, spaceAfter=1),
                       ParagraphStyle("t2", parent=body, leftIndent=16, spaceAfter=1, fontSize=8, leading=11)]
    width = A4[0] - 2 * inch
    story = [Spacer(1, 60),
             para("EyeNova", ParagraphStyle("t", parent=heads[1], fontSize=24, leading=30, alignment=1, textColor=colors.black)),
             Spacer(1, 30), para("Low Level Design Document", heads[1]),
             para("Multi-Tenant Clinic SaaS", body), para(VERSION, body),
             Spacer(1, 16), para(AUTHOR, body),
             PageBreak(),
             para("Table of Contents", heads[1]), toc, PageBreak()]
    for kind, value in items:
        if isinstance(kind, int):
            if value.endswith("Document History"):
                story.append(PageBreak())
            heading = para(value, heads[kind])
            if kind < 3:
                heading.toc_level = kind - 1
            story.append(heading)
        elif kind == "table":
            cols = len(value[0])
            longest = [max(min(max(len(row[c]) for row in value if c < len(row)), 60) + 8, 16) for c in range(cols)]
            table = Table([[para(c, cell) for c in row[:cols]] for row in value],
                          colWidths=[width * n / sum(longest) for n in longest], repeatRows=1)
            table.setStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DCE6F2"))])
            story += [table, Spacer(1, 8)]
        elif kind == "code":
            story.append(Preformatted(value, code, maxLineLength=90, newLineChars=""))
        elif kind == "image":
            path, caption = value
            picture_width, picture_height = picture_size(path)
            story.append(KeepTogether([Image(path, picture_width, picture_height), Spacer(1, 4),
                                       para(caption, body)]))
        elif kind == "bullet":
            story.append(para("• " + value, body))
        else:
            story.append(para(value, body))

    def footer(canvas, doc):
        canvas.setFont("Body", 7)
        canvas.drawString(inch, 0.6 * inch, "EyeNova • " + VERSION)
        canvas.drawRightString(A4[0] - inch, 0.6 * inch, f"Page {doc.page}")

    report = Report(str(STEM) + ".pdf", pagesize=A4, title="EyeNova Low Level Design")
    frame = Frame(inch, inch, width, A4[1] - 2 * inch)
    report.addPageTemplates(PageTemplate(frames=frame, onPage=footer))
    report.multiBuild(story)


if __name__ == "__main__":
    items = list(blocks(STEM.with_suffix(".md").read_text(encoding="utf-8")))
    build_docx(items)
    build_pdf(items)
    print("Rebuilt", STEM.name + ".docx and .pdf")
