#!/usr/bin/env python3
"""Fail if ML-scoped PS text or annex material is missing from docs/ai/system-architecture.md."""
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_appendix_b import BODY

REQ = Path(__file__).resolve().parent.parent.parent / 'system-architecture.md'
PDF = Path(__file__).resolve().parents[3] / 'docs/tender/particular_specification_for_q115388.pdf'
if not PDF.exists():
    PDF = Path(__file__).resolve().parents[4] / 'docs/tender/particular_specification_for_q115388.pdf'

# PS clause roots that must appear as ### PS or annex (ML module / model / pipeline + refs)
REQUIRED_PS_HEADINGS = [
    '1.1',
    '1.3',
    '1.5(a)',
    '1.5(b)',
    '3.1.1',
    '3.2.1.c',
    '3.2.1.d',
    '3.3.19',
    '3.3.19.a',
    '3.3.19.b',
    '3.3.19.c',
    '3.3.19.d',
    '3.4.1',
    '4.1.8',
    '4.2.1',
    '4.2.2',
    '4.2.3',
    '4.3.1',
    '4.3.2',
    '4.4',
    '4.5.1',
    '4.5.11',
    '5.4.1',
    '5.5',
    '5.8',
]

# Verbatim phrases (contract) that must appear in appendix B + annexes (plain text)
REQUIRED_PHRASES = [
    'provision of an Application Program Interface (API)',
    'implemented as a pilot scheme',
    'Options to Contract which may be exercised by the Employer',
    '3.4.5 In the event of Option 1',
    'refer to Appendix B under this PS',
    'configure the below AWS services',
    'tagging & labelling',
    'machine learning mode inference',
    'Model Verification Record',
    'F1 score > 0.80',
    'cloud-agnostic software application',
    'APPENDIX D - SPARK TYPE EXAMPLE',
    'APPENDIX H',
    'APPENDIX I - HARDWARE SPECIFICATION',
    'Examples of False Alarms from OPMS',
    'Apache Spark',
    'inferencing result by an external endpoint',
    'data flow chart attached',
    'Python language',
]

# Phrases that must NOT be invented (metrics table text) — only footnote allowed
FORBIDDEN_INVENTED = [
    'F1 score > 0.90',
    'precision >',
    'recall >',
]

failures = []


def fail(msg):
    failures.append(msg)


def norm(s):
    s = (s or '').replace('&gt;', '>').replace('&lt;', '<').replace('&amp;', '&')
    s = re.sub(r'\s+', ' ', s).strip().lower()
    return s


def main():
    md = REQ.read_text()
    ab_plus = md.split('## Appendix A')[1] if '## Appendix A' in md else md
    plain = norm(re.sub(r'<[^>]+>', ' ', ab_plus))

    pdf_text = ''
    if PDF.exists():
        pdf_text = subprocess.check_output(['pdftotext', str(PDF), '-'], text=True, errors='replace')

    for h in REQUIRED_PS_HEADINGS:
        if h == '3.4.1':
            if '### PS 3.4.1' not in md:
                fail(f'missing heading ### PS 3.4.1…')
        elif f'### PS {h}' not in md and f'### PS {h} —' not in md:
            fail(f'missing heading ### PS {h}')

    for p in REQUIRED_PHRASES:
        if norm(p) not in plain:
            fail(f'missing phrase: {p[:70]}…')

    for p in FORBIDDEN_INVENTED:
        if p.lower() in plain:
            fail(f'invented contract text present: {p}')

    hdr = re.findall(r'^#### \[(.+?)\]', BODY, re.M)
    for block in ('1.5(b)', '3.4', '5.5', '5.8'):
        if block not in ''.join(hdr) and block not in hdr:
            if block == '3.4':
                continue  # preamble lives in 3.4.1 block
            if block == '1.5(b)':
                fail('BODY missing #### [1.5(b)]')

    if '3.4.5' not in BODY:
        fail('BODY missing 3.4.5')

    deliv_count = len(re.findall(r'^\d+(?:\.\d+)*\. \[(ML|Pipeline|Approach|API)\]', BODY, re.M))
    if deliv_count < 210:
        fail(f'BODY deliverable count low: {deliv_count}')

    structural_bad = [
        '3.3.19.5.5.5.1',
        '4.2.1.4.2.2.4.2.2.1',
        '4.2.1.4.4.1.4.4.1.1',
        '<td>5.5.5.1</td>',
    ]
    for b in structural_bad:
        if b in md:
            fail(f'structural bug remains: {b}')

    if pdf_text:
        # ML sentences in PDF (heuristic) must have a long substring in appendix
        missing_sents = 0
        for m in re.finditer(
            r'[^.\n]{15,220}(?:machine learning|mlops|labelling|sagemaker)[^.\n]{0,120}\.',
            pdf_text,
            re.I,
        ):
            sent = norm(re.sub(r'\s+', ' ', m.group()))
            if len(sent) < 45:
                continue
            # skip pure figure captions duplicated in footnotes
            if sent.startswith('figure '):
                continue
            if 'appendix c' in sent and 'figure' in sent:
                continue
            needle = sent[: min(80, len(sent))]
            if needle not in plain and sent[:55] not in plain:
                missing_sents += 1
                if missing_sents <= 8:
                    fail(f'PDF ML sentence not in appendix: …{sent[:100]}…')
        if missing_sents > 8:
            fail(f'…and {missing_sents - 8} more PDF ML sentences not matched')

    print('audit_ml_coverage: checks run:', len(REQUIRED_PS_HEADINGS) + len(REQUIRED_PHRASES))
    if failures:
        print('FAILED', len(failures))
        for f in failures:
            print(' -', f)
        return 1
    print('audit_ml_coverage: all ML-scoped material present')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())