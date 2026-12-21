#!/usr/bin/env python3
"""Regenerate Appendix B as Item / Subitem tables from build_appendix_b BODY."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_appendix_b import BODY

REQ = Path(__file__).resolve().parent.parent.parent / 'system-architecture.md'

INTRO = """## Appendix B. Contract requirements

Verbatim extracts from Particular Specification Q115388 (Issue 2, Rev. 1). ++**Machine learning module**++, ++**model**++, and ++**pipeline**++ clauses only.

### How to read this appendix

Each **PS ###** section may include contract lead-in text above the table, then the requirement table. **Item** = that section’s PS clause root; **Subitem** = full dotted path for each bullet; **Type** and **Requirement** as below.

| Column | Meaning |
| ------ | ------- |
| **Item** | PS clause root for the section (e.g. `3.3.19`, `4.2.1`, `1.5(a)`). Same value for every row in that section’s table. |
| **Subitem** | Full PS reference (e.g. `4.2.1.1.1`, `3.2.1.c`, `4.5.11.35`). |
| **Type** | `[ML]`, `[Pipeline]`, `[Approach]`, or `[API]`. |
| **Requirement (verbatim)** | PS wording for that row. |

### Deliverable prefixes

| Prefix | Meaning |
|--------|---------|
| **[ML]** | Models, labels, metrics, labelling, inference outputs, model performance |
| **[Pipeline]** | Training/inference jobs, deploy, registry, ingest, pre-processing, MLOps execution |
| **[Approach]** | Design choices, analytics method, MLOps, deployment constraints |
| **[API]** | Interfaces and data access (MMI, OACS API, job/dataset CRUD) |

"""

PS_APPENDICES = """
---

## Appendix C. PS Appendix D — Spark type example (verbatim)

APPENDIX D - SPARK TYPE EXAMPLE

The type of spark should consider the presence of overhead line equipment near the spark:

Model in OACS of EAL:

- Class of spark is only determined by the spark size in the picture.
- NormalSpark = small spark that did not cover the OHL in the picture.

Model of Delivered System:

- Class of spark determined by spark size AND presence of other OHL equipment in the picture.
- NormalSpark include small spark that did not cover the OHL in the picture AND normal-sized spark near OHL equipment.

The below type of OHL equipment should be included in the consideration of the classification of the type of spark:

*(In the issued PS PDF, the OHL equipment list continues as a figure on page 54; it is not machine-readable text.)*

---

## Appendix D. PS Appendix H — False positive cases example (verbatim)

APPENDIX H – FALSE POSITIVE CASES EXAMPLE

| Case | Example |
| ---- | ------- |
| Tunnel Paint / Label | |
| Celling Grid | |
| Black | |
| Lighting | |
| Star | |
| Cloud | |
| Sky | |
| Building | |

*(PS lists an “Example” image for each case; those examples are figures only in Issue 2 Rev. 1.)*

---

## Appendix E. PS Appendix I — Hardware specification (verbatim)

APPENDIX I - HARDWARE SPECIFICATION

Please refer separate document.

---

## Appendix F. PS Appendix B — Examples of false alarms from OPMS (verbatim)

APPENDIX B - Examples of False Alarms from OPMS

The following are the image examples of the excessive electric arc alarms from OPMS, including true and false alarm. In the both cases below, OPMS gives “Excessive electric arc” alarm. However, only one of them has visible electric arc hence should be regarded as true alarm from OPMS, while the other is a false alarm from OPMS.

| Alarm Type | OPMS Alarm | Image |
| ---------- | ---------- | ----- |
| True Alarm | Excessive electric arc (燃弧时长) | *(figure in PS)* |
| False Alarm | Excessive electric arc (燃弧时长) | *(figure in PS)* |

*(Example images are figures only in Issue 2 Rev. 1; table structure and alarm type labels are verbatim from the PS.)*

"""

DELIV = re.compile(r'^(\d+(?:\.\d+)*)\.\s+\[(ML|Pipeline|Approach|API)\]\s+(.*)$')
OPT = re.compile(r'^(\d+)\.\s+(~~.+~~)\s*$')
HDR = re.compile(r'^#### \[(.+?)\]\s*(.*)$')
SEC_45 = re.compile(r'^4\.5\.(\d+)\s+(.+)$')
CLAUSE_TITLE = re.compile(r'^([\d.]+(?:\([a-z]\))?)\s+(.+)$')


def html_esc(s):
    return (
        (s or '')
        .replace('&', '&amp;')
        .replace('<', '&lt;')
        .replace('>', '&gt;')
    )


_MARKUP = re.compile(r'\+\+\*\*(.+?)\*\*\+\+|~~(.+?)~~')


def format_ps_markup(s):
    """PS highlight ++**…**++ (bold+underline) and optional ~~…~~ in HTML table cells."""
    if not s:
        return ''
    out = []
    i = 0
    for m in _MARKUP.finditer(s):
        if m.start() > i:
            out.append(html_esc(s[i : m.start()]))
        if m.group(1) is not None:
            out.append(f'<strong><u>{html_esc(m.group(1))}</u></strong>')
        else:
            out.append(f'<del>{html_esc(m.group(2))}</del>')
        i = m.end()
    out.append(html_esc(s[i:]))
    return ''.join(out)


def ps_base_id(clause_id, sub45=None):
    if sub45 is not None:
        return f'4.5.{sub45}'
    cid = clause_id.split('–')[0].strip()
    cid = re.sub(r'\([a-z]\)', '', cid)
    return cid


def table_item_id(clause_id, ps_base):
    """Item column: section root as in PS headings (keeps e.g. `1.5(a)`; ranges use left segment e.g. `3.4.1`)."""
    cid = (clause_id or '').split('–')[0].strip()
    if re.match(r'^[\d.]+(\([a-z]\))?$', cid):
        return cid
    return ps_base


def full_ps_ref(ps_base, key):
    """`{section_ps_base}.{outline_key}` — outline keys in BODY are relative to the section root."""
    ps_base = (ps_base or '').rstrip('.')
    if not key or key == '—':
        return ps_base
    key = str(key).lstrip('.')
    if re.match(r'^3\.4\.\d+$', key):
        return key
    if key.startswith(ps_base + '.'):
        return key
    return f'{ps_base}.{key}'


# Leading PS numbering echoed in contract bullets (e.g. "5.5.3 The performance…")
_LEADING_PS = re.compile(r'^(\d+(?:\.\d+)*(?:\([a-z]\))?(?:\.[a-z](?:\.\d+)*)?)')


def subitem_ref(ps_base, key, text=None):
    """Full path from PS root: use contract-printed numbering in text when present."""
    ps_base = (ps_base or '').rstrip('.')
    t = (text or '').strip()
    m = re.match(r'^(\d+(?:\.\d+)+)\s', t)
    if m:
        cand = m.group(1)
        if cand == ps_base or cand.startswith(ps_base + '.'):
            return cand
        # Same major section (e.g. clause 5.5, text says 5.5.3)
        if ps_base.rsplit('.', 1)[0] == cand.rsplit('.', 1)[0] and cand.startswith(
            ps_base.split('.')[0] + '.'
        ):
            return cand
    m2 = re.match(r'^(\d+\.\d+\.\d+)\s', t)
    if m2 and m2.group(1) == ps_base:
        return m2.group(1)
    return full_ps_ref(ps_base, key)


def depth(key):
    if re.match(r'^[\d.]+$', key):
        return key.count('.')
    return 0


def is_intro(text):
    t = (text or '').rstrip().lower()
    return (
        t.endswith('following:')
        or t.endswith('following requirements:')
        or t.endswith('limited to:')
        or t.endswith('not limited to:')
        or 'with the following requirements' in t
        or 'following technical requirements' in t
    )


class Node:
    __slots__ = ('key', 'tag', 'text', 'children')

    def __init__(self, key, tag=None, text=None):
        self.key = key
        self.tag = tag
        self.text = text
        self.children = []


def add_node(roots, stack, key, tag, text):
    node = Node(key, tag, text)
    d = depth(key)
    while stack and stack[-1][0] >= d:
        stack.pop()
    if not stack:
        roots.append(node)
    else:
        stack[-1][1].children.append(node)
    stack.append((d, node))


def emit_table(roots, ps_base, flat_singles=None, table_item=None):
    table_item = table_item or ps_base
    rows = []

    def add_row(key, tag, text, ref_base=None, clause_only=False):
        full_ref = subitem_ref(ps_base, key, text)
        if clause_only or full_ref == table_item:
            subitem = '—'
        else:
            subitem = full_ref
        rows.append({
            'item': table_item,
            'ref': subitem,
            'type': tag if tag else None,
            'req': text or '',
        })

    if flat_singles:
        for tag, text in flat_singles:
            rows.append({
                'item': table_item,
                'ref': '—',
                'type': tag,
                'req': text or '',
            })
        if not roots:
            return render_html_table(rows)

    def child_ref_base(ref_base, node):
        """Use parent subitem as base when intro row owns children (e.g. PS 5.5.6)."""
        if node.tag and is_intro(node.text):
            pr = subitem_ref(ref_base, node.key, node.text)
            if pr != ref_base:
                return pr
            m = re.match(r'^(5\.5\.6)\s', (node.text or '').strip())
            if m:
                return m.group(1)
        return ref_base

    def walk(nodes, ref_base):
        for node in nodes:
            if node.children:
                lab = (node.text or '').strip()
                next_base = child_ref_base(ref_base, node)
                if node.tag and is_intro(node.text):
                    add_row(node.key, node.tag, node.text, ref_base)
                    walk(node.children, next_base)
                elif lab and not node.tag:
                    add_row(node.key, None, lab, ref_base)
                    walk(node.children, next_base)
                elif node.tag and lab:
                    add_row(node.key, node.tag, node.text, ref_base)
                    walk(node.children, next_base)
                else:
                    walk(node.children, ref_base)
            else:
                add_row(node.key, node.tag, node.text, ref_base)

    for root in roots:
        if root.children:
            lab = (root.text or '').strip()
            next_base = child_ref_base(ps_base, root)
            if root.tag and lab:
                add_row(root.key, root.tag, root.text, ps_base)
                walk(root.children, next_base)
            elif lab and not root.tag:
                add_row(root.key, None, lab, ps_base)
                walk(root.children, next_base)
            else:
                walk(root.children, ps_base)
        else:
            ref_key = root.key
            if '3.4.1' in ps_base or re.match(r'^\d+$', root.key):
                m = re.match(r'^(3\.4\.\d+)', root.text or '')
                if m:
                    ref_key = m.group(1)
            add_row(ref_key, root.tag, root.text, ps_base)

    return render_html_table(rows)


def render_html_table(rows):
    if not rows:
        return '_No deliverables._'
    parts = [
        '<table>',
        '<thead>',
        '<tr><th>Item</th><th>Subitem</th><th>Type</th><th>Requirement (verbatim)</th></tr>',
        '</thead>',
        '<tbody>',
    ]
    i = 0
    while i < len(rows):
        item = rows[i]['item']
        j = i
        while j < len(rows) and rows[j]['item'] == item:
            j += 1
        span = j - i
        for k in range(i, j):
            r = rows[k]
            parts.append('<tr>')
            if k == i:
                parts.append(
                    f'<td rowspan="{span}">{format_ps_markup(item)}</td>'
                )
            typ = f'<strong>[{html_esc(r["type"])}]</strong>' if r['type'] else '—'
            parts.append(f'<td>{html_esc(r["ref"])}</td>')
            parts.append(f'<td>{typ}</td>')
            parts.append(f'<td>{format_ps_markup(r["req"])}</td>')
            parts.append('</tr>')
        i = j
    parts.append('</tbody>')
    parts.append('</table>')
    return '\n'.join(parts)


def clause_ref_prefixes(clause_id):
    ps_base = ps_base_id(clause_id)
    item = table_item_id(clause_id, ps_base)
    root = clause_id.split('–')[0].strip()
    out = []
    for x in (item, ps_base, root):
        if x and x not in out:
            out.append(x)
    return out


def strip_leading_clause_ref(line, refs):
    s = (line or '').strip()
    for ref in refs:
        prefix = ref + ' '
        if s.startswith(prefix):
            return s[len(prefix) :]
        if s == ref:
            return ''
    return line


def section_heading(clause_id, ctx_lines):
    rest = list(ctx_lines)
    if not rest:
        return f'### PS {clause_id}', rest
    refs = clause_ref_prefixes(clause_id)
    m = CLAUSE_TITLE.match(rest[0].strip())
    if m:
        num, t = m.group(1), m.group(2)
        num_ok = num in refs or clause_id.startswith(num.split('(')[0])
        if num_ok:
            short = len(t) < 72 and not t.lower().startswith('the contractor')
            if short:
                return f'### PS {clause_id} — {t}', rest[1:]
            if not t.lower().startswith('the contractor'):
                return f'### PS {clause_id} — {t}', rest[1:]
    rest[0] = strip_leading_clause_ref(rest[0], refs)
    if not rest[0].strip():
        rest = rest[1:]
    return f'### PS {clause_id}', rest


CONFUSION_MATRIX_HTML = """<table>
<thead>
<tr><th></th><th colspan="2">Predicted</th></tr>
<tr><th></th><th>Image with Electric Arc</th><th>Overhead Line image</th></tr>
</thead>
<tbody>
<tr><th scope="row">Image with Electric Arc</th><td>TP (True Positive)</td><td>FN (False Negative)</td></tr>
<tr><th scope="row">Overhead Line image</th><td>FP (False Positive)</td><td>TN (True Negative)</td></tr>
</tbody>
</table>"""


def _is_confusion_matrix_ascii_line(line):
    s = (line or '').strip()
    if not s:
        return True
    if s == 'Predicted':
        return True
    if 'Overhead Line image' in s and 'FP' not in s and 'TN' not in s:
        return True
    if s.startswith('Image with') or s == 'Electric Arc':
        return True
    if 'TP (True Positive)' in s or 'FN (False Negative)' in s:
        return True
    if s.startswith('Overhead') and 'FP' in s:
        return True
    if 'FP (False Positive)' in s or 'TN (True Negative)' in s:
        return True
    if s == 'Line image':
        return True
    return False


def format_ps_55_context(lines):
    """Replace ASCII confusion-matrix block (PS 5.5.2) with an HTML table."""
    if not lines:
        return lines
    out = []
    i = 0
    while i < len(lines):
        if (lines[i] or '').strip() == 'Predicted':
            while i < len(lines) and _is_confusion_matrix_ascii_line(lines[i]):
                i += 1
            out.append(CONFUSION_MATRIX_HTML)
            continue
        out.append(lines[i])
        i += 1
    return out


def append_context(out, lines):
    lines = [ln for ln in lines if ln is not None and ln.strip() != '']
    if not lines:
        return
    for ln in lines:
        out.append(ln)
    out.append('')


def normalize_subctx(ps_ref, lines):
    if not lines:
        return lines
    refs = [ps_ref, ps_base_id(ps_ref)]
    out = list(lines)
    out[0] = strip_leading_clause_ref(out[0], refs)
    if not (out[0] or '').strip():
        out = out[1:]
    return out


def is_ps_letter_line(line):
    """PS sub-clause lead-in: `a.` … or `++**c. …**++`."""
    s = re.sub(r'\*\*', '', (line or '').strip()).strip('+').strip()
    return bool(re.match(r'^[a-d]\.', s))


def letter_item_title(ctx_lines, letter):
    """Text after `a.`–`d.` lead-in (verbatim, incl. ++ markup)."""
    pref = f'{letter}.'
    for ln in ctx_lines or []:
        s = (ln or '').strip()
        if s.startswith(pref):
            return s[len(pref) :].strip()
        inner = re.sub(r'^\+\+|\+\+$', '', s).strip('*').strip()
        if inner.startswith(pref):
            return inner[len(pref) :].strip().strip('*').strip()
    return ''


def shallow_node(node):
    return Node(node.key, node.tag, node.text)


def parse_body(body):
    parts = re.split(r'(?=^#### \[)', body.strip(), flags=re.M)
    sections = []
    for part in parts:
        if not part.strip():
            continue
        lines = part.splitlines()
        m = HDR.match(lines[0])
        if not m:
            continue
        clause_id = m.group(1).strip()
        clause_note = (m.group(2) or '').strip()
        if clause_note and clause_note.startswith('Optional'):
            clause_id = clause_id  # keep
        i = 1
        ctx = []
        roots = []
        stack = []
        flat_singles = []
        optional_rows = []
        letter_c = False
        subsection_45 = None  # (num, title)

        while i < len(lines):
            line = lines[i]
            dm = DELIV.match(line)
            if dm:
                key, tag, text = dm.group(1), dm.group(2), dm.group(3)
                if clause_id.startswith('3.2.1') and letter_c and key == '1':
                    add_node(roots, stack, 'c', tag, text)
                elif clause_id.startswith('3.2.1'):
                    add_node(roots, stack, f'd.{key}', tag, text)
                elif subsection_45:
                    add_node(roots, stack, key, tag, text)
                else:
                    add_node(roots, stack, key, tag, text)
                i += 1
                continue
            om = OPT.match(line)
            if om:
                optional_rows.append(('—', om.group(1), om.group(2)))
                i += 1
                continue
            sm = SEC_45.match(line.strip())
            if sm and clause_id == '[4.5]':
                if subsection_45 and roots:
                    sections.append((subsection_45, [], roots, []))
                    roots, stack = [], []
                subsection_45 = (sm.group(1), sm.group(2).strip())
                i += 1
                continue
            if line.strip().startswith('c.') and clause_id.startswith('3.2.1'):
                letter_c = True
                ctx.append(line)
                i += 1
                continue
            if line.strip().startswith('d.') and clause_id.startswith('3.2.1'):
                letter_c = False
                ctx.append(line)
                i += 1
                continue
            if not line.strip():
                if ctx and ctx[-1] != '':
                    ctx.append('')
                i += 1
                continue
            ctx.append(line)
            i += 1

        if clause_id == '[4.5]':
            if subsection_45 and roots:
                sections.append((subsection_45, ctx, roots, []))
            elif roots:
                sections.append((None, ctx, roots, flat_singles))
            for sub in sections:
                yield ('4.5', sub[0], sub[1], sub[2], sub[3], clause_id)
            continue

        if optional_rows:
            for _, num, text in optional_rows:
                flat_singles.append(('—', text))

        sections.append((clause_id, ctx, roots, flat_singles, optional_rows))
    return sections


def main():
    # Simpler manual parse loop
    out = [INTRO.rstrip(), '']
    lines = BODY.strip().splitlines()
    i = 0
    while i < len(lines):
        if not lines[i].startswith('#### ['):
            i += 1
            continue
        m = HDR.match(lines[i])
        clause_id = m.group(1)
        i += 1
        ctx = []
        roots = []
        stack = []
        flat = []
        letter_c = False
        in_45 = clause_id.startswith('4.5') and not clause_id.startswith('4.5.')

        if clause_id == '4.5':
            out.append('### PS 4.5 — ++**Machine learning pipeline**++')
            out.append('')
            sub_ctx = []
            sub_roots = []
            sub_stack = []
            sub_title = None
            sub_seq = 0
            while i < len(lines) and not lines[i].startswith('#### ['):
                line = lines[i]
                sm = SEC_45.match(line.strip())
                dm = DELIV.match(line)
                if sm:
                    if sub_title and (sub_roots or sub_ctx):
                        h = f'### PS 4.5.{sub_title[0]} — {sub_title[1]}'
                        out.append(h)
                        out.append('')
                        append_context(
                            out,
                            normalize_subctx(f'4.5.{sub_title[0]}', sub_ctx),
                        )
                        out.append(emit_table(sub_roots, f'4.5.{sub_title[0]}'))
                        out.append('')
                    sub_title = (sm.group(1), sm.group(2).strip())
                    sub_ctx, sub_roots, sub_stack = [], [], []
                    sub_seq = 0
                    i += 1
                    continue
                if dm:
                    sub_seq += 1
                    add_node(
                        sub_roots,
                        sub_stack,
                        str(sub_seq),
                        dm.group(2),
                        dm.group(3),
                    )
                elif line.strip():
                    sub_ctx.append(line)
                i += 1
            if sub_title:
                h = f'### PS 4.5.{sub_title[0]} — {sub_title[1]}'
                out.append(h)
                out.append('')
                append_context(
                    out,
                    normalize_subctx(f'4.5.{sub_title[0]}', sub_ctx),
                )
                out.append(emit_table(sub_roots, f'4.5.{sub_title[0]}'))
                out.append('')
            continue

        while i < len(lines) and not lines[i].startswith('#### ['):
            line = lines[i]
            dm = DELIV.match(line)
            om = OPT.match(line)
            if dm:
                key, tag, text = dm.group(1), dm.group(2), dm.group(3)
                if clause_id.startswith('3.2.1') and letter_c and key == '1':
                    add_node(roots, stack, 'c', tag, text)
                elif clause_id.startswith('3.2.1'):
                    add_node(roots, stack, f'd.{key}', tag, text)
                else:
                    add_node(roots, stack, key, tag, text)
            elif om:
                add_node(roots, stack, om.group(1), '', om.group(2))
            elif line.strip().startswith('c.') and clause_id.startswith('3.2.1'):
                letter_c = True
                ctx.append(line)
            elif line.strip().startswith('d.') and clause_id.startswith('3.2.1'):
                letter_c = False
                ctx.append(line)
            elif line.strip():
                ctx.append(line)
            i += 1

        if clause_id.startswith('3.2.1'):
            c_roots = [r for r in roots if r.key == 'c']
            d_roots = [r for r in roots if str(r.key).startswith('d.')]
            c_title = letter_item_title(ctx, 'c')
            d_title = letter_item_title(ctx, 'd')
            if c_title:
                out.append(f'### PS 3.2.1.c — {c_title}')
            else:
                out.append('### PS 3.2.1.c')
            out.append('')
            if c_roots:
                out.append(emit_table(c_roots, '3.2.1', table_item='3.2.1.c'))
                out.append('')
            if d_title:
                out.append(f'### PS 3.2.1.d — {d_title}')
            else:
                out.append('### PS 3.2.1.d')
            out.append('')
            if d_roots:
                out.append(emit_table(d_roots, '3.2.1', table_item='3.2.1.d'))
                out.append('')
            continue

        if clause_id == '3.3.19':
            h, ctx_after = section_heading(clause_id, ctx)
            out.append(h)
            out.append('')
            ctx_body = [
                ln for ln in ctx_after if ln is not None and not is_ps_letter_line(ln)
            ]
            append_context(out, ctx_body)
            intro_roots = [r for r in roots if r.key in ('1', '2', '3', '4')]
            node5 = next((r for r in roots if r.key == '5'), None)
            if node5:
                intro_roots = intro_roots + [shallow_node(node5)]
            if intro_roots:
                out.append(emit_table(intro_roots, '3.3.19', table_item='3.3.19'))
                out.append('')
                out.append(
                    '*(In the issued PS PDF (Issue 2 Rev. 1), no enumerated AWS '
                    'services appear after “configure the below AWS services” on '
                    'pages 10–11.)*'
                )
                out.append('')
            if node5 and node5.children:
                sections_3319 = (
                    ('a', lambda k: k == '5.1' or str(k).startswith('5.1.')),
                    ('b', lambda k: k in ('5.2', '5.3')),
                    ('c', lambda k: k == '5.4'
                    or str(k).startswith('5.4.')
                    or k == '5.5'
                    or str(k).startswith('5.5.')),
                    ('d', lambda k: k == '5.6' or str(k).startswith('5.6.')),
                )
                for letter, match in sections_3319:
                    bucket = [c for c in node5.children if match(str(c.key))]
                    if not bucket:
                        continue
                    title = letter_item_title(ctx_after, letter)
                    if title:
                        out.append(f'### PS 3.3.19.{letter} — {title}')
                    else:
                        out.append(f'### PS 3.3.19.{letter}')
                    out.append('')
                    out.append(
                        emit_table(
                            bucket,
                            '3.3.19',
                            table_item=f'3.3.19.{letter}',
                        )
                    )
                    out.append('')
            continue

        if '3.4.1' in clause_id:
            pass  # heading added in branch below
        else:
            h, ctx = section_heading(clause_id, ctx)
            out.append(h)
        out.append('')
        ctx = [c for c in ctx if c is not None]
        while ctx and ctx[-1] == '':
            ctx.pop()
        if clause_id == '5.5':
            node2 = next((r for r in roots if r.key == '2'), None)
            roots_lead = [r for r in roots if r.key == '1']
            roots_tail = [r for r in roots if r.key not in ('1', '2')]
            matrix_bits = format_ps_55_context(ctx)
            if roots_lead:
                out.append(emit_table(roots_lead, '5.5', table_item='5.5'))
                out.append('')
            if matrix_bits:
                append_context(out, matrix_bits)
            if node2 or roots_tail:
                tail_roots = []
                if node2:
                    tail_roots.append(node2)
                tail_roots.extend(roots_tail)
                out.append(emit_table(tail_roots, '5.5', table_item='5.5'))
                out.append('')
            if roots_tail:
                last = next((r for r in roots_tail if r.key == '3'), None)
                if last and 'performance metrics for EAL' in (last.text or ''):
                    out.append(
                        '*(In the issued PS PDF, the performance metrics for EAL '
                        'following §5.5.3 appear as a figure on page 27; they are '
                        'not machine-readable text.)*'
                    )
                    out.append('')
            continue

        append_context(out, ctx)

        if '3.4.1' in clause_id:
            out.append('### PS 3.4.1–3.4.5 — Optional items')
            out.append('')
            out.append(emit_table(roots, '3.4.1', table_item='3.4.1'))
            out.append('')
            continue

        singles = []
        ps_base = ps_base_id(clause_id)
        if len(roots) == 1 and roots[0].key == '1' and not roots[0].children:
            if clause_id in ('1.1', '1.3', '4.2.2', '4.2.3', '4.3.1') or len(roots[0].text) > 60:
                singles = [(roots[0].tag, roots[0].text)]
                roots = []

        item_col = table_item_id(clause_id, ps_base)
        if singles and not roots:
            out.append(emit_table([], ps_base, singles, table_item=item_col))
        else:
            out.append(
                emit_table(
                    roots,
                    ps_base,
                    singles if singles else None,
                    table_item=item_col,
                )
            )
        if clause_id == '4.2.3':
            out.append(
                '*(PS Appendix C: Machine learning module MMI examples Figures '
                '4a–5d are figures only in Issue 2 Rev. 1.)*'
            )
        out.append('')

    text = REQ.read_text()
    head, _, _ = text.partition('## Appendix B. Contract requirements\n')
    body = '\n'.join(out).rstrip() + '\n\n' + PS_APPENDICES.lstrip()
    REQ.write_text(head + body)
    print('ok', REQ)


def flatten_ordered(roots):
    out = []

    def walk(ns):
        for n in ns:
            if n.children:
                walk(n.children)
            else:
                out.append(n)

    walk(roots)
    return out


if __name__ == '__main__':
    main()