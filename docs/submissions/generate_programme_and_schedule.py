#!/usr/bin/env python3
"""Master Programme and Schedule of Submissions, same cover as Key Personnel."""

from datetime import date, timedelta
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path("/home/gabriel/mtr-oacs-k4436/docs/submissions")
LOGO = ROOT / "_assets" / "kodifly-logo.png"

NAVY = RGBColor(0x1F, 0x38, 0x64)
BLUE = RGBColor(0x2E, 0x74, 0xB5)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
GREY = RGBColor(0x59, 0x59, 0x59)
MUTED = RGBColor(0x5A, 0x6A, 0x7A)
NAVY_HEX = "1F3864"
META = "DCE6F1"
ZEBRA = "F4F7FB"

START = date(2026, 11, 25)


def fmt(d):
    return d.strftime("%-d %b %Y")


def plus_weeks(n):
    return START + timedelta(weeks=n)


def plus_days(n):
    return START + timedelta(days=n)


W = {n: fmt(plus_weeks(n)) for n in (0, 4, 7, 10, 13, 16, 19, 46, 48, 50, 52)}
DUE_7 = fmt(plus_days(7))
DUE_14 = fmt(plus_days(14))
TRAINING = plus_weeks(46)
TC = plus_weeks(50)
TRAINING_PLAN = fmt(TRAINING - timedelta(weeks=8))
TRAINING_MANUAL = fmt(TRAINING - timedelta(days=14))
TC_PLAN = fmt(TC - timedelta(days=14))
AFTER_TC = fmt(TC + timedelta(days=7))

NAVY = NAVY  # keep names used below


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


def set_table_borders(table, color="C5CED9", sz="4"):
    tblPr = table._tbl.tblPr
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
    trpr.append(OxmlElement("w:cantSplit"))


def set_run(run, text, size=11, bold=False, italic=False, color=None):
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.name = "Calibri"
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(attr), "Calibri")
    if color is not None:
        run.font.color.rgb = color


def bottom_border(paragraph, color="1F3864", sz="12"):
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


def paragraph(doc, text="", size=11, bold=False, italic=False, color=None, align=None, before=0, after=6):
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
    p = paragraph(doc, text, size=14, bold=True, color=BLUE, before=12, after=4)
    bottom_border(p, "2E74B5", "12")
    p.paragraph_format.keep_with_next = True
    return p


def body(doc, text, size=11):
    return paragraph(doc, text, size=size, before=2, after=6)


def cell_text(cell, text, size=10, bold=False, color=None):
    cell.paragraphs[0].clear()
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(1)
    p.paragraph_format.line_spacing = 1.05
    set_run(p.add_run(), text, size=size, bold=bold, color=color)
    set_cell_margins(cell, 60)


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
            tcPr = cell._tc.get_or_add_tcPr()
            tcW = tcPr.find(qn("w:tcW"))
            if tcW is None:
                tcW = OxmlElement("w:tcW")
                tcPr.append(tcW)
            tcW.set(qn("w:w"), str(int(w * 567)))
            tcW.set(qn("w:type"), "dxa")


def styled_table(doc, headers, rows, widths, font=9):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    set_table_borders(table)
    set_widths(table, widths)
    for j, h in enumerate(headers):
        cell = table.rows[0].cells[j]
        shade(cell, NAVY_HEX)
        cell_text(cell, h, size=font, bold=True, color=WHITE)
    trpr = table.rows[0]._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    trpr.append(el)
    prevent_row_split(table.rows[0])
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = table.rows[i + 1].cells[j]
            if i % 2 == 1:
                shade(cell, ZEBRA)
            cell_text(cell, val, size=font, bold=(j == 0))
        prevent_row_split(table.rows[i + 1])
    return table


def label_table(doc, pairs, c0, c1):
    table = doc.add_table(rows=len(pairs), cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    set_table_borders(table)
    set_widths(table, [c0, c1])
    for i, (a, b) in enumerate(pairs):
        left, right = table.rows[i].cells
        shade(left, META)
        cell_text(left, a, size=11, bold=True, color=NAVY)
        cell_text(right, b, size=11)
        prevent_row_split(table.rows[i])
    return table


def apply_section(section, landscape, header_right):
    if landscape:
        section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width = Cm(29.7)
        section.page_height = Cm(21.0)
        tab = "14900"
    else:
        section.page_width = Cm(21.0)
        section.page_height = Cm(29.7)
        tab = "10080"
    section.top_margin = Cm(1.5)
    section.bottom_margin = Cm(1.45)
    section.left_margin = Cm(1.5)
    section.right_margin = Cm(1.5)
    section.different_first_page_header_footer = True
    section.header_distance = Cm(0.45)
    section.footer_distance = Cm(0.4)

    hp = section.header.paragraphs[0]
    hp.clear()
    hp.paragraph_format.space_before = Pt(0)
    hp.paragraph_format.space_after = Pt(1)
    hp.add_run().add_picture(str(LOGO), height=Cm(0.55))
    pPr = hp._p.get_or_add_pPr()
    tabs = OxmlElement("w:tabs")
    tab_el = OxmlElement("w:tab")
    tab_el.set(qn("w:val"), "right")
    tab_el.set(qn("w:pos"), tab)
    tabs.append(tab_el)
    pPr.append(tabs)
    set_run(hp.add_run(), "\t" + header_right, size=9, color=MUTED)
    bottom_border(hp, "1F3864", "10")

    fp = section.footer.paragraphs[0]
    fp.clear()
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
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


def cover(doc, kicker, title_lines, pairs, note, logo_cm, c0, c1):
    logo = paragraph(doc, align=WD_ALIGN_PARAGRAPH.CENTER, before=2, after=4)
    logo.add_run().add_picture(str(LOGO), width=Cm(logo_cm))
    rule = paragraph(doc, before=0, after=4)
    bottom_border(rule, "1F3864", "18")
    for i, line in enumerate(title_lines):
        paragraph(
            doc,
            line,
            size=26 if i == 0 else 14,
            bold=(i == 0),
            color=NAVY if i == 0 else BLUE,
            align=WD_ALIGN_PARAGRAPH.CENTER,
            before=4 if i == 0 else 0,
            after=1,
        )
    paragraph(
        doc,
        kicker,
        size=11,
        italic=True,
        color=GREY,
        align=WD_ALIGN_PARAGRAPH.CENTER,
        before=2,
        after=8,
    )
    label_table(doc, pairs, c0, c1)
    if note:
        paragraph(doc, note, size=10, italic=True, color=GREY, before=8, after=2)


def approval(doc, width, sign_date=""):
    doc.add_page_break()
    heading(doc, "Approval")
    body(doc, "Submitted under Particular Specification section 13.")
    half = width / 2
    table = doc.add_table(rows=5, cols=2)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(table)
    set_widths(table, [half, half])
    for j, h in enumerate(("Submitted by the Contractor", "Recorded by the Engineer")):
        shade(table.rows[0].cells[j], NAVY_HEX)
        cell_text(table.rows[0].cells[j], h, size=11, bold=True, color=WHITE)
    rows = (
        ("Name:  Leo Yu", "Name:"),
        ("Post:  Project Manager, Kodifly Limited", "Post:"),
        ("Signature:", "Signature:"),
        (f"Date:  {sign_date}".rstrip(), "Date:"),
    )
    for i, (a, b) in enumerate(rows, 1):
        cell_text(table.rows[i].cells[0], a, size=11)
        cell_text(table.rows[i].cells[1], b, size=11)
        prevent_row_split(table.rows[i])
        if i == 3:
            for cell in table.rows[i].cells:
                cell.paragraphs[0].paragraph_format.space_after = Pt(16)
    prevent_row_split(table.rows[0])


def new_doc(landscape, header_right, core_title, core_subject):
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    apply_section(doc.sections[0], landscape, header_right)
    doc.core_properties.title = core_title
    doc.core_properties.subject = core_subject
    doc.core_properties.author = "Kodifly Limited"
    doc.core_properties.category = "Submission"
    return doc


def save(doc, name):
    path = ROOT / name
    doc.save(str(path))
    print(f"wrote {path}")
    return path


COVER_PAIRS_COMMON = [
    ("Date", "4 December 2026"),
    ("Contract", "Q115388"),
    ("Works", "K4436 and C6067"),
    ("Purchase order", "8001012"),
    ("Commencement", f"{fmt(START)} (purchase order)"),
    ("Prepared for", "MTR Corporation Limited"),
    ("Contractor", "Kodifly Limited（高迪飛有限公司）"),
    ("Submitted by", "Leo Yu, Project Manager"),
]


def build_programme():
    doc = new_doc(
        False,
        "KDF-MTR-MP-001  ·  Master Programme  ·  Rev. 1.0",
        "KDF-MTR-MP-001 Contractor's Master Programme",
        "Q115388 Contractor's Master Programme",
    )
    heading(doc, "1.  Basis of the dates")
    body(
        doc,
        "Commencement is 25 November 2026, the date of Purchase Order 8001012. Particular Specification section 12.7 defines commencement as the date of the Letter of Acceptance. This programme uses the purchase order date. Section 12.1 is the base scope for TML and TCL. Completion of the whole of the Works is 52 weeks after commencement, 24 November 2027. The purchase order states delivery on 30 November 2027. Section 12.6 notes that these dates may change with the progress of the project.",
    )
    body(
        doc,
        "Options in sections 12.2 to 12.5 (Light Rail, Kwun Tong Line, East Rail migration, and mast counting) start only when MTR confirms the option. They are not on this base programme.",
    )

    heading(doc, "2.  Base scope")
    body(doc, "Target completion dates from Particular Specification section 12.1.")
    styled_table(
        doc,
        ["Item", "Work", "Contract offset", "Target date"],
        [
            ["1", "Commencement", "Letter of Acceptance", W[0]],
            ["2", "System design for the API, MMI, and backend (TML)", "Commencement + 4 weeks", W[4]],
            ["3", "System development and UI (TML)", "Commencement + 7 weeks", W[7]],
            ["4", "Implementation, testing, integration, and maintenance (TML)", "Commencement + 10 weeks", W[10]],
            ["5", "System design for the API, MMI, and backend (TCL)", "Commencement + 13 weeks", W[13]],
            ["6", "System development and UI (TCL)", "Commencement + 16 weeks", W[16]],
            ["7", "Implementation, testing, integration, and maintenance (TCL)", "Commencement + 19 weeks", W[19]],
            ["8", "Training plan and material", "Commencement + 46 weeks", W[46]],
            ["9", "Operation manual", "Commencement + 48 weeks", W[48]],
            ["10", "Test and commissioning specification and record", "Commencement + 50 weeks", W[50]],
            ["11", "Completion of the whole of the Works", "Commencement + 52 weeks", W[52]],
        ],
        [1.5, 8.6, 4.2, 3.1],
        font=9,
    )

    heading(doc, "3.  Information the Engineer provides")
    body(
        doc,
        "Section 12.8. These are the dates by which the Engineer delivers the information. The programme holds section 12.1 only if this information arrives by the date shown.",
    )
    styled_table(
        doc,
        ["Information", "Needed by", "Why"],
        [
            ["OPMS video and alarm export for TML and TCL, including a full traffic day (at least 800 HD clips of 5 seconds)", f"Before TML design closes ({W[4]})", "Ingest design, and results by noon the next day"],
            ["OPMS username and password. The API specification arrived on 4 Dec 2026. There is no login.", f"Before TML design closes ({W[4]})", "The OPMS connection cannot start without it"],
            ["Infrared footage, and the East Rail labelled sets", f"Before TML design closes ({W[4]})", "The infrared model and the class examples"],
            ["East Rail OACS metrics for normal spark, spark, excessive spark, and yellow flame", f"Before TML implementation closes ({W[10]})", "Section 5.5.3: beat East Rail on those four classes"],
            ["Equipment mapping table (Appendix D naming)", f"Before TML design closes ({W[4]})", "Spark type uses the nearby overhead-line equipment"],
            ["AWS landing-zone account, DNS hostname, and SSL certificate", f"Before TML implementation ({W[10]})", "Hosting is in MTR Data Studio's landing zone"],
            ["Free-issue notebooks for operation and maintenance", f"Before the training material ({W[46]})", "Free-issue list in the specification"],
            ["A sample of maintenance dates (CSV or Excel)", f"Before TML development and UI close ({W[7]})", "Before-and-after maintenance view"],
        ],
        [7.2, 4.6, 5.6],
        font=8.5,
    )

    heading(doc, "4.  System Design and System Prototype")
    body(
        doc,
        "Particular Specification section 12.1 governs this programme. The System Design and the System Prototype are both submitted by the completion of system design: 23 December 2026 for TML and 24 February 2027 for TCL.",
    )

    heading(doc, "5.  Programme chart")
    body(
        doc,
        "A bar is the section 12.1 window for that stage. It is not a separate start or finish date. The training session is in the window to 24 November 2027, after the training material and before completion.",
    )
    styled_table(
        doc,
        ["Stage", "To 23 Dec", "To 3 Feb", "To 7 Apr", "To 13 Oct", "To 24 Nov"],
        [
            ["OPMS connection, TML", "■", "", "", "", ""],
            ["MMI, backend, labelling, training, deployment, retraining, TML", "", "■", "", "", ""],
            ["OPMS connection, TCL", "", "", "■", "", ""],
            ["MMI, backend, labelling, training, deployment, retraining, TCL", "", "", "■", "", ""],
            ["UAT, Model Verification Record, cut-over, migration", "", "", "", "■", ""],
            ["Training session (at least 4 hours)", "", "", "", "", "■"],
        ],
        [7.6, 2.0, 2.0, 2.0, 2.0, 2.0],
        font=8,
    )
    return save(doc, "[KDF-MTR-MP-001]-[Master Programme]-[08_12_2026]-[Kodifly].docx")


def build_schedule():
    doc = new_doc(
        True,
        "KDF-MTR-SS-001  ·  Schedule of Submissions  ·  Rev. 1.0",
        "KDF-MTR-SS-001 Schedule of Submissions",
        "Q115388 Schedule of Submissions",
    )
    heading(doc, "1.  Register")
    rows = [
        ["S01", "Key Personnel", "§13", "7 days after commencement", DUE_7, "Approval"],
        ["S02", "Contractor's Master Programme", "§13", "7 days from commencement", DUE_7, "Approval"],
        ["S03", "Schedule of Submissions", "§13", "7 days from commencement", DUE_7, "Comment"],
        ["S04", "Contractor's 4-week rolling programme", "§13", "Weekly", "Each week from 25 Nov 2026", "Information"],
        ["S05", "Safety Plan", "§13", "14 days from commencement", DUE_14, "Approval"],
        ["S06", "Quality Plan", "§13", "14 days from commencement", DUE_14, "Approval"],
        ["S07", "Reliability Plan", "§13", "14 days from commencement", DUE_14, "Approval"],
        ["S08", "System Prototype", "§12.1", "By completion of system design", "23 Dec 2026 (TML); 24 Feb 2027 (TCL)", "Approval"],
        ["S09", "System Design", "§12.1", "By completion of system design", "23 Dec 2026 (TML); 24 Feb 2027 (TCL)", "Approval"],
        ["S10", "Software Release Note", "§13", "7 days after each software change", "—", "Information"],
        ["S11", "UAT Plan", "§13", "28 days before the first UAT", "—", "Approval"],
        ["S12", "UAT Specification", "§13", "14 days before the first UAT", "—", "Approval"],
        ["S13", "UAT Record", "§13", "7 days after each UAT", "—", "Approval"],
        ["S14", "Model Verification Record", "§13", "7 days after all UAT", "—", "Approval"],
        ["S15", "Training Plan", "§13", "8 weeks before training starts", "—", "Approval"],
        ["S16", "Training Manual", "§10.2", "14 days after completion of T&C", fmt(TC + timedelta(days=14)), "Approval"],
        ["S17", "T&C Plan", "§13", "14 days before commissioning starts", "—", "Approval"],
        ["S18", "T&C Records", "§13", "7 days after each off-site test and commissioning", "—", "Approval"],
        ["S19", "Source Code", "§13", "7 days after completion of T&C", AFTER_TC, "Approval"],
        ["S20", "Operations and Maintenance Manual", "§10.3", "14 days after completion of T&C", fmt(TC + timedelta(days=14)), "Approval"],
        ["S21", "Monthly contract status report", "§11.2.1", "Monthly, with the progress meeting", "Each month", "—"],
        ["S22", "Two-week rolling programme", "§12", "Before any works start", "—", "Approval"],
    ]
    styled_table(
        doc,
        ["Ref.", "Submission", "Clause", "When it is due", "Working date", "Review", "Engineer's record"],
        [row + [""] for row in rows],
        [1.4, 5.2, 2.2, 5.2, 6.4, 2.4, 3.5],
        font=8,
    )

    heading(doc, "2.  Notes")
    body(
        doc,
        "1. System Design and the System Prototype. Particular Specification section 12.1 governs. Both are submitted by the completion of system design: 23 December 2026 for TML and 24 February 2027 for TCL.",
        size=10,
    )
    body(
        doc,
        f"2. {fmt(TC)} is the completion of T&C (section 12.1 item 10). "
        f"The Training Manual and the O&M Manual are due on {fmt(TC + timedelta(days=14))} (sections 10.2 and 10.3). "
        f"Source code is due on {AFTER_TC}.",
        size=10,
    )
    return save(doc, "[KDF-MTR-SS-001]-[Schedule of Submissions]-[08_12_2026]-[Kodifly].docx")


if __name__ == "__main__":
    assert W[4] == "23 Dec 2026"
    assert W[52] == "24 Nov 2027"
    assert DUE_7 == "2 Dec 2026"
    assert DUE_14 == "9 Dec 2026"
    build_programme()
    build_schedule()
