#!/usr/bin/env python3
"""Read-only checks after render_appendix_item_subitem.py."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_appendix_b import BODY

REQ = Path(__file__).resolve().parent.parent.parent / 'system-architecture.md'
PDF = (
    Path(__file__).resolve().parents[4]
    / 'docs/tender/particular_specification_for_q115388.pdf'
)
if not PDF.exists():
    PDF = Path(__file__).resolve().parents[3] / 'docs/tender/particular_specification_for_q115388.pdf'

HDR = re.compile(r'^#### \[(.+?)\]')
PS_H = re.compile(r'^### PS (.+)$')

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


def main():
    body_clauses = []
    for line in BODY.splitlines():
        m = HDR.match(line.strip())
        if m:
            body_clauses.append(m.group(1))

    md = REQ.read_text()
    ps_heads = [m.group(1) for line in md.splitlines() if (m := PS_H.match(line))]

    check('<td>5.5.5.1</td>' not in md, 'stale §5.5.6 children as 5.5.5.x')
    check('5.5.6.1' in md and '5.5.6.2' in md, '5.5.6.1–3 subitems missing')
    check(md.count('<td>4.4.3</td>') == 1, 'duplicate 4.4.3 subitem rows')
    check('4.5.4.10' not in md, '4.5 still uses flat counter 10 in subitem')
    check('4.5.4.1' in md, '4.5.4.1 subitem missing after renumber')
    i55 = md.find('<td>5.5.2</td>')
    check(i55 > 0 and 'True Positive (TP)' in md[i55 : i55 + 500], '5.5.2 row missing definition text')
    check('Appendix C. PS Appendix D' in md, 'PS Appendix D block missing')
    check('Please refer separate document.' in md, 'PS Appendix I verbatim missing')
    check('§1–§5' in md.split('## Appendix B')[0], 'main body not stripped')

    for bad in ('**Deliverables**', '**Preamble**'):
        check(bad not in md, f'forbidden label {bad}')

    check(len(ps_heads) >= 30, f'expected many PS sections, got {len(ps_heads)}')
    check('3.3.19.5.5.5.1' not in md, '§3.3.19.c alarm subitems still have extra .5')
    check('4.2.1.4.2.2.4.2.2.1' not in md, '§4.2.1 conflated subitem paths remain')
    check('4.2.1.4.4.1.4.4.1.1' not in md, '§4.2.1 inference subitem conflation remains')
    check('<td>4.2.1.4.2.2.1</td>' in md, '§4.2.1.4.2.2.1 expected')
    check('3.4.5' in md, 'PS 3.4.5 missing')
    check('refer to Appendix B under this' in md, '1.5(a) Appendix B cross-ref missing')
    check('Appendix F. PS Appendix B' in md, 'PS Appendix B annex missing')
    check('Figures 4a–5d' in md or 'Figures 4a-5d' in md, 'Appendix C figure footnote missing')

    # duplicate subitems in same section (heuristic)
    ab, _, _ = md.partition('## Appendix B. Contract requirements\n')
    ab, _, _ = ab.rpartition('## Appendix C.')
    dup = re.findall(r'<td>([0-9.]+)</td>\s*<td><strong>', ab)
    from collections import Counter

    for ref, n in Counter(dup).items():
        if n > 1 and ref.startswith(('4.2.1.', '4.3.2.')):
            failures.append(f'duplicate subitem {ref} x{n}')
            break

    print('PS section headings:', len(ps_heads))
    if failures:
        print('FAILED:')
        for f in failures:
            print(' -', f)
        return 1
    print('All validation checks passed.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())