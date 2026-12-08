#!/usr/bin/env python3
"""Key Personnel submission with a cover and the Kodifly logo."""

from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Emu, Pt, RGBColor, Twips

ROOT = Path("/home/gabriel/mtr-oacs-k4436/docs/submissions")
LOGO = ROOT / "_assets" / "kodifly-logo.png"
OUT = ROOT / "[KDF-MTR-KP-001]-[Key Personnel]-[08_12_2026]-[Kodifly].docx"

NAVY = RGBColor(0x1F, 0x38, 0x64)
BLUE = RGBColor(0x2E, 0x74, 0xB5)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
GREY = RGBColor(0x59, 0x59, 0x59)
MUTED = RGBColor(0x5A, 0x6A, 0x7A)
NAVY_HEX = "1F3864"
BLUE_HEX = "2E74B5"
META = "DCE6F1"
ZEBRA = "F4F7FB"
LINE = "D0D7E2"


def shade(cell, fill):
    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcpr.append(shd)


def set_cell_margins(cell, dxa=60):
    tcpr = cell._tc.get_or_add_tcPr()
    mar = OxmlElement("w:tcMar")
    for edge in ("top", "left", "bottom", "right"):
        node = OxmlElement(f"w:{edge}")
        node.set(qn("w:w"), str(dxa))
        node.set(qn("w:type"), "dxa")
        mar.append(node)
    tcpr.append(mar)


def set_table_borders(table, color="D0D7E2", sz="4"):
    tbl = table._tbl
    tblPr = tbl.tblPr if tbl.tblPr is not None else OxmlElement("w:tblPr")
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), sz)
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), color)
        borders.append(el)
    tblPr.append(borders)


def prevent_row_split(row):
    trpr = row._tr.get_or_add_trPr()
    cant = OxmlElement("w:cantSplit")
    trpr.append(cant)


def set_run(run, text, size=11, bold=False, italic=False, color=None, font="Calibri"):
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.name = font
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(attr), font)
    if color is not None:
        run.font.color.rgb = color


def bottom_border(paragraph, color="2E74B5", sz="12"):
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), sz)
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), color)
    pBdr.append(bottom)
    pPr.append(pBdr)


def add_page_field(paragraph, instr):
    run = paragraph.add_run()
    r = run._r

    def fld(kind):
        el = OxmlElement("w:fldChar")
        el.set(qn("w:fldCharType"), kind)
        r.append(el)

    fld("begin")
    instr_el = OxmlElement("w:instrText")
    instr_el.set(qn("xml:space"), "preserve")
    instr_el.text = f" {instr} "
    r.append(instr_el)
    fld("end")
    run.font.size = Pt(9)
    run.font.name = "Calibri"
    run.font.color.rgb = MUTED


def paragraph(doc, text="", size=11, bold=False, italic=False, color=None, align=None, before=0, after=6, space=None):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.line_spacing = 1.08
    if align is not None:
        p.alignment = align
    if text:
        set_run(p.add_run(), text, size=size, bold=bold, italic=italic, color=color)
    return p


def heading(doc, text):
    p = paragraph(doc, text, size=14, bold=True, color=BLUE, before=14, after=4)
    bottom_border(p)
    return p


def subheading(doc, text):
    return paragraph(doc, text, size=12, bold=True, color=NAVY, before=10, after=2)


def body(doc, text):
    return paragraph(doc, text, size=11, before=2, after=6)


def cell_text(cell, text, size=10, bold=False, color=None, align=None):
    cell.paragraphs[0].clear()
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(1)
    p.paragraph_format.line_spacing = 1.05
    if align is not None:
        p.alignment = align
    set_run(p.add_run(), text, size=size, bold=bold, color=color)
    set_cell_margins(cell, 70)


def set_widths(table, widths):
    table.autofit = False
    table.allow_autofit = False
    tbl = table._tbl
    tblPr = tbl.tblPr
    tblW = tblPr.find(qn("w:tblW"))
    if tblW is None:
        tblW = OxmlElement("w:tblW")
        tblPr.append(tblW)
    total = sum(widths)
    tblW.set(qn("w:w"), str(int(total * 567)))
    tblW.set(qn("w:type"), "dxa")
    grid = tbl.find(qn("w:tblGrid"))
    if grid is not None:
        for child in list(grid):
            grid.remove(child)
    else:
        grid = OxmlElement("w:tblGrid")
        tblPr.addnext(grid)
    for w in widths:
        gc = OxmlElement("w:gridCol")
        gc.set(qn("w:w"), str(int(w * 567)))
        grid.append(gc)
    for row in table.rows:
        for cell, w in zip(row.cells, widths):
            cell.width = Cm(w)
            tc = cell._tc
            tcPr = tc.get_or_add_tcPr()
            tcW = tcPr.find(qn("w:tcW"))
            if tcW is None:
                tcW = OxmlElement("w:tcW")
                tcPr.append(tcW)
            tcW.set(qn("w:w"), str(int(w * 567)))
            tcW.set(qn("w:type"), "dxa")


def styled_table(doc, headers, rows, widths, header=True, font=9.5):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    set_table_borders(table, "C5CED9", "4")
    set_widths(table, widths)
    for j, h in enumerate(headers):
        cell = table.rows[0].cells[j]
        shade(cell, NAVY_HEX)
        cell_text(cell, h, size=font, bold=True, color=WHITE)
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = table.rows[i + 1].cells[j]
            if i % 2 == 1:
                shade(cell, ZEBRA)
            cell_text(cell, val, size=font, bold=(j == 0))
        prevent_row_split(table.rows[i + 1])
    trpr = table.rows[0]._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    trpr.append(el)
    prevent_row_split(table.rows[0])
    return table


def label_table(doc, pairs, c0=4.4, c1=12.4):
    table = doc.add_table(rows=len(pairs), cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    set_table_borders(table, "C5CED9", "4")
    set_widths(table, [c0, c1])
    for i, (a, b) in enumerate(pairs):
        left, right = table.rows[i].cells
        shade(left, META)
        cell_text(left, a, size=11, bold=True, color=NAVY)
        cell_text(right, b, size=11)
        prevent_row_split(table.rows[i])
    return table


def add_header_footer(section):
    section.different_first_page_header_footer = True
    section.header_distance = Cm(0.55)
    section.footer_distance = Cm(0.5)

    hp = section.header.paragraphs[0]
    hp.clear()
    hp.alignment = WD_ALIGN_PARAGRAPH.LEFT
    hp.paragraph_format.space_before = Pt(0)
    hp.paragraph_format.space_after = Pt(2)
    logo_run = hp.add_run()
    logo_run.add_picture(str(LOGO), height=Cm(0.62))
    pPr = hp._p.get_or_add_pPr()
    tabs = OxmlElement("w:tabs")
    tab = OxmlElement("w:tab")
    tab.set(qn("w:val"), "right")
    tab.set(qn("w:pos"), "10080")
    tabs.append(tab)
    pPr.append(tabs)
    set_run(hp.add_run(), "\tKDF-MTR-KP-001  ·  Key Personnel  ·  Rev. 1.0", size=9, color=MUTED)
    bottom_border(hp, "1F3864", "10")

    fp = section.footer.paragraphs[0]
    fp.clear()
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fp.paragraph_format.space_before = Pt(2)
    set_run(fp.add_run(), "Kodifly Limited  ·  Page ", size=9, color=MUTED)
    add_page_field(fp, "PAGE")
    set_run(fp.add_run(), " of ", size=9, color=MUTED)
    add_page_field(fp, "NUMPAGES")

    cover_f = section.first_page_footer.paragraphs[0]
    cover_f.clear()
    cover_f.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_run(
        cover_f.add_run(),
        "Kodifly Limited",
        size=9,
        color=MUTED,
    )
    section.first_page_header.paragraphs[0].clear()


def build():
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(1.7)
    section.bottom_margin = Cm(1.7)
    section.left_margin = Cm(1.7)
    section.right_margin = Cm(1.7)
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    add_header_footer(section)

    title = heading(doc, "1.  Organisation")
    title.paragraph_format.keep_with_next = True
    cite = body(doc, "Particular Specification section 13.")
    cite.paragraph_format.keep_with_next = True
    styled_table(
        doc,
        ["Name", "Post"],
        [
            ["Leo Yu", "Project Manager"],
            ["Henry Wong", "Director"],
            ["Kane Mak", "Project Coordinator"],
            ["Hira Khan", "Project Coordinator"],
            ["Nafis Ul Islam", "System Analyst"],
            ["Sarim Malik", "Analyst Programmer"],
            ["Zuha Umar", "Analyst Programmer"],
            ["Umama Qasim", "Analyst Programmer"],
        ],
        [8.0, 9.6],
        font=11,
    )

    core = doc.core_properties
    core.title = "KDF-MTR-KP-001 Key Personnel"
    core.subject = "Q115388 Key Personnel for Engineer Approval"
    core.author = "Kodifly Limited"
    core.category = "Submission"

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    build()
