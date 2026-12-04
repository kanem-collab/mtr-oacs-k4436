# Kick-off presentation — 1 Dec 2026

**Deck:** [`MTR-OACS-kickoff-1Dec2026-v4.pptx`](MTR-OACS-kickoff-1Dec2026-v4.pptx)  
**Slides:** 29 — see [`manifest.json`](manifest.json) (media filenames + speaker notes per slide).

## Extracted `ppt/media`

[`media/`](media/) contains every file embedded in the deck (29 slide PNGs + GIFs on slides 18–19, 21–22).

**Important:** Several slides (including **slide 6 — alarm classes**) are stored as a **single full-slide raster** (`image-6-1.png` only). PowerPoint does not embed separate photos for each spark tier; the kick-off slide is one flattened PNG. The **original OPMS stills** are in the IRSC paper:

| Taxonomy use | Source |
|--------------|--------|
| Identified 1–4 (spark tiers) | OPMS peak frames in [`docs/ai/taxonomy/images/`](../../../ai/taxonomy/images/) (`*-e{fault_id}.jpg`); draft PDF: [`oacs-ai-taxonomy-v0-client-report.pdf`](../../../ai/taxonomy/oacs-ai-taxonomy-v0-client-report.pdf) |
| False-positive 1–8 | PS Appendix H (`pdfimages` in client pack script) |

Regenerate: `python3 ai/scripts/build_taxonomy_client_pack.py`