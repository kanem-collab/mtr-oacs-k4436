#!/usr/bin/env python3
"""Insert an MTR submission cover as the first page of a finished document."""

from copy import deepcopy
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ASSETS = Path("/home/gabriel/mtr-oacs-k4436/docs/submissions/_assets")
MTR = ASSETS / "mtr-logo.png"
KODIFLY = ASSETS / "kodifly-logo.png"

NAVY = RGBColor(0x1B, 0x3A, 0x4B)
RED = RGBColor(0xA5, 0x17, 0x3F)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
GREY = RGBColor(0x55, 0x55, 0x55)
RED_HEX = "A5173F"
NAVY_HEX = "1B3A4B"
LABEL = "F6F1F3"


def shade(cell, fill):
    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcpr.append(shd)


def set_cell_margins(cell, dxa=80):
    tcpr = cell._tc.get_or_add_tcPr()
    mar = OxmlElement("w:tcMar")
    for edge in ("top", "left", "bottom", "right"):
        node = OxmlElement(f"w:{edge}")
        node.set(qn("w:w"), str(dxa))
        node.set(qn("w:type"), "dxa")
        mar.append(node)
    tcpr.append(mar)


def set_run(run, text, size=11, bold=False, italic=False, color=None, font="Times New Roman"):
    run.text = text
    run.bold = bold
    run.italic = italic
    run.font.size = Pt(size)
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


def borders(table, color="E4D5DA", sz="4"):
    tblPr = table._tbl.tblPr
    el = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        n = OxmlElement(f"w:{edge}")
        n.set(qn("w:val"), "single")
        n.set(qn("w:sz"), sz)
        n.set(qn("w:space"), "0")
        n.set(qn("w:color"), color)
        el.append(n)
    tblPr.append(el)


def no_borders(table):
    tblPr = table._tbl.tblPr
    el = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        n = OxmlElement(f"w:{edge}")
        n.set(qn("w:val"), "nil")
        el.append(n)
    tblPr.append(el)


def set_widths(table, widths):
    table.autofit = False
    table.allow_autofit = False
    tbl = table._tbl
    tblPr = tbl.tblPr
    tblW = tblPr.find(qn("w:tblW"))
    if tblW is None:
        tblW = OxmlElement("w:tblW")
        tblPr.append(tblW)
    tblW.set(qn("w:w"), str(int(sum(widths) * 567)))
    tblW.set(qn("w:type"), "dxa")
    grid = tbl.find(qn("w:tblGrid"))
    if grid is None:
        grid = OxmlElement("w:tblGrid")
        tblPr.addnext(grid)
    else:
        for child in list(grid):
            grid.remove(child)
    for w in widths:
        gc = OxmlElement("w:gridCol")
        gc.set(qn("w:w"), str(int(w * 567)))
        grid.append(gc)
    for row in table.rows:
        for cell, w in zip(row.cells, widths):
            cell.width = Cm(w)


def cell_text(cell, text, size=11, bold=False, color=None, align=None):
    p = cell.paragraphs[0]
    p.clear()
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(1)
    if align is not None:
        p.alignment = align
    set_run(p.add_run(), text, size=size, bold=bold, color=color)
    set_cell_margins(cell)


def para(doc, text="", size=11, bold=False, italic=False, color=None, align=None, before=0, after=4):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.space_after = Pt(after)
    if align is not None:
        p.alignment = align
    if text:
        set_run(p.add_run(), text, size=size, bold=bold, italic=italic, color=color)
    return p


def red_rule(doc):
    p = para(doc, before=2, after=8)
    pPr = p._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "18")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), RED_HEX)
    pBdr.append(bottom)
    pPr.append(pBdr)
    return p


def box_paragraph(paragraph):
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    for edge in ("top", "left", "bottom", "right"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "12")
        el.set(qn("w:space"), "2")
        el.set(qn("w:color"), "FF0000")
        pBdr.append(el)
    pPr.append(pBdr)


BOX_OFF = "\u2610"
BOX_ON = "\u2612"
TYPES = (
    ("Specification", "System Design", "Circuit Design"),
    ("Samples", "Drawing", "Method Statements"),
    ("Programme", "T&C Procedures", "Maintenance / Operating Manuals"),
    ("Others", "", ""),
)


def tick(name, chosen):
    mark = BOX_ON if name in chosen else BOX_OFF
    return f"{mark}  {name}" if name else ""


def build_cover_elements(doc, spec, wide):
    """Submission form: document type, contractor signature, and the Engineer's approval."""
    table = doc.add_table(rows=16, cols=4)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    borders(table, "000000", "8")
    set_widths(table, [4.2, 4.6, 4.4, 4.4])

    def span(row, text, size=12, bold=False, align=WD_ALIGN_PARAGRAPH.CENTER, after=2):
        row.cells[0].merge(row.cells[3])
        cell_text(row.cells[0], text, size=size, bold=bold, align=align)
        row.cells[0].paragraphs[0].paragraph_format.space_after = Pt(after)

    def pair(row, label, value):
        cell_text(row.cells[0], label, size=11, bold=True)
        row.cells[1].merge(row.cells[3])
        cell_text(row.cells[1], value, size=11)

    span(table.rows[0], spec["form_title"], size=13, bold=True, after=4)
    span(table.rows[1], "MTR CORPORATION LIMITED", size=12, bold=True, after=2)
    pair(table.rows[2], "PROJECT TITLE", "Provision of Overhead Line Alarm Classification System and Dashboard for TML & TCL")
    pair(table.rows[3], "CONTRACT NO.", "Q115388    ·    K4436 & C6067    ·    PO 8001012")
    pair(table.rows[4], "CONTRACTOR", "Kodifly Limited")

    labels = ("Document Request No.", "Document Title", "Rev.", "Date of Approval Request")
    values = (spec["ref"], spec["short_name"], "1.0", spec["date"])
    for cell, text in zip(table.rows[5].cells, labels):
        cell_text(cell, text, size=9, bold=True)
        # underline the label, as on the BEEO form
        for run in cell.paragraphs[0].runs:
            run.underline = True
    for cell, text in zip(table.rows[6].cells, values):
        cell_text(cell, text, size=10)

    chosen = set(spec["ticks"])
    type_row = table.rows[7]
    type_row.cells[0].merge(type_row.cells[3])
    host = type_row.cells[0]
    host.paragraphs[0].clear()
    set_run(host.paragraphs[0].add_run(), "Type of Submissions", size=11, bold=True)
    set_cell_margins(host)
    for trio in TYPES:
        p = host.add_paragraph()
        p.paragraph_format.space_before = Pt(1)
        p.paragraph_format.space_after = Pt(1)
        set_run(p.add_run(), "          ".join(tick(name, chosen) for name in trio if name), size=11)

    submit = table.rows[8]
    submit.cells[0].merge(submit.cells[3])
    sc = submit.cells[0]
    sc.paragraphs[0].clear()
    set_run(sc.paragraphs[0].add_run(), f"We hereby submit this document for {spec['purpose']}:", size=11, bold=True)
    p = sc.add_paragraph()
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(2)
    set_run(p.add_run(), f"{spec['ref']}   {spec['short_name']}", size=11, bold=True)
    set_cell_margins(sc)

    for cell, text in zip(table.rows[9].cells, ("Name", "Position", "Signature", "Date")):
        cell_text(cell, text, size=11, bold=True)
        for run in cell.paragraphs[0].runs:
            run.underline = True
    for cell, text in zip(table.rows[10].cells, ("Leo Yu", "Project Manager", "", spec["date"])):
        cell_text(cell, text, size=11)
        cell.paragraphs[0].paragraph_format.space_before = Pt(10)
        cell.paragraphs[0].paragraph_format.space_after = Pt(10)

    span(table.rows[11], spec["record_heading"], size=12, bold=True, align=WD_ALIGN_PARAGRAPH.LEFT, after=2)

    responses = (
        "Document reviewed without objection",
        "Document reviewed without objection subject to incorporation of comments below",
        "Document rejected with comments stated below",
    )
    # rebuild rows 12 as three response rows: the table was created with 16 rows,
    # rows 12-14 are the three responses, row 15 comments would collide.
    # Layout below uses rows 12, 13, 14 for responses and we add comments after the table.
    for i, wording in enumerate(responses):
        row = table.rows[12 + i]
        cell_text(row.cells[0], "Response:" if i == 0 else "", size=11, bold=True)
        row.cells[1].merge(row.cells[2])
        cell_text(row.cells[1], wording, size=10)
        cell_text(row.cells[3], BOX_OFF, size=14, align=WD_ALIGN_PARAGRAPH.CENTER)

    span(table.rows[15], "Comments:\n\n\n", size=11, bold=True, align=WD_ALIGN_PARAGRAPH.LEFT, after=8)

    sign = doc.add_table(rows=2, cols=4)
    sign.alignment = WD_TABLE_ALIGNMENT.CENTER
    sign.style = "Table Grid"
    borders(sign, "000000", "8")
    set_widths(sign, [4.2, 4.6, 4.4, 4.4])
    for cell, text in zip(sign.rows[0].cells, ("Name", "Position", "Signature", "Date")):
        cell_text(cell, text, size=11, bold=True)
        for run in cell.paragraphs[0].runs:
            run.underline = True
    for cell in sign.rows[1].cells:
        cell_text(cell, "", size=11)
        cell.paragraphs[0].paragraph_format.space_before = Pt(14)
        cell.paragraphs[0].paragraph_format.space_after = Pt(14)


def cover_sectpr(original, landscape):
    sect = deepcopy(original)
    for tag in ("w:headerReference", "w:footerReference"):
        for el in list(sect.findall(qn(tag))):
            sect.remove(el)
    # drop "different first page" so this one-page section stays plain
    title = sect.find(qn("w:titlePg"))
    if title is not None:
        sect.remove(title)
    pgSz = sect.find(qn("w:pgSz"))
    if pgSz is None:
        pgSz = OxmlElement("w:pgSz")
        sect.append(pgSz)
    # The MTR title page is portrait, including in front of the landscape schedule.
    pgSz.set(qn("w:w"), "11906")
    pgSz.set(qn("w:h"), "16838")
    if qn("w:orient") in pgSz.attrib:
        del pgSz.attrib[qn("w:orient")]
    return sect


def insert_cover(path, spec):
    doc = Document(path)
    body = doc.element.body
    before = list(body)
    landscape = doc.sections[0].page_width > doc.sections[0].page_height
    wide = landscape
    build_cover_elements(doc, spec, wide)
    new_nodes = [c for c in list(body) if c not in before and c.tag != qn("w:sectPr")]
    original_sect = body.find(qn("w:sectPr"))
    sect = cover_sectpr(original_sect, landscape)
    typ = OxmlElement("w:type")
    typ.set(qn("w:val"), "nextPage")
    sect.insert(0, typ)
    break_p = OxmlElement("w:p")
    pPr = OxmlElement("w:pPr")
    pPr.append(sect)
    break_p.append(pPr)
    anchor = before[0]
    for node in new_nodes:
        anchor.addprevious(node)
    anchor.addprevious(break_p)
    doc.save(path)
    print(f"covered {path}")


SPECS = {
    "kp": {
        "form_title": "KEY PERSONNEL SUBMISSION",
        "ref": "KDF-MTR-KP-001",
        "date": "7 December 2026",
        "short_name": "Key Personnel",
        "purpose": "approval",
        "record_heading": "Submission for Approval:",
        "ticks": ["Others"],
    },
    "mp": {
        "form_title": "CONTRACTOR'S MASTER PROGRAMME SUBMISSION",
        "ref": "KDF-MTR-MP-001",
        "date": "7 December 2026",
        "short_name": "Master Programme",
        "purpose": "approval",
        "record_heading": "Submission for Approval:",
        "ticks": ["Programme"],
    },
    "ss": {
        "form_title": "SCHEDULE OF SUBMISSIONS",
        "ref": "KDF-MTR-SS-001",
        "date": "7 December 2026",
        "short_name": "Schedule of Submissions",
        "purpose": "comment",
        "record_heading": "Submission for Comment:",
        "ticks": ["Others"],
    },
}


if __name__ == "__main__":
    src = Path("/home/gabriel/mtr-oacs-k4436/docs/submissions")
    downloads = Path("/home/gabriel/Downloads")
    names = {
        "kp": "[KDF-MTR-KP-001]-[Key Personnel]-[07_12_2026]-[Kodifly].docx",
        "mp": "[KDF-MTR-MP-001]-[Master Programme]-[07_12_2026]-[Kodifly].docx",
        "ss": "[KDF-MTR-SS-001]-[Schedule of Submissions]-[07_12_2026]-[Kodifly].docx",
    }
    for key, name in names.items():
        target = downloads / name
        # Start from the clean generated file, not a copy that already has a broken cover.
        target.write_bytes((src / name).read_bytes())
        insert_cover(target, SPECS[key])
        (src / name).write_bytes(target.read_bytes())
