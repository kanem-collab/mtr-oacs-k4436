# OACS AI model class definitions (client pack)

**Contract class list (PS alarm labels):** [`../system-architecture.md`](../system-architecture.md) §2.3.2. This folder is the MTR-facing report, figures, and PDF build.

Regenerate everything (images, Product-AI source, PDF, and copies below):

```bash
python3 ai/scripts/build_taxonomy_client_pack.py
```

| Deliverable | Path |
|-------------|------|
| **PDF (open in editor)** | [oacs-ai-taxonomy-v0-client-report.pdf](./oacs-ai-taxonomy-v0-client-report.pdf) |
| Equipment reference stills | `images/mtr-ocs-neutral-section-e521236.jpg`, `images/mtr-orcr-phase-break-e493317*.jpg` from `data/test_data/521236_left.mp4`, `493317.mp4` |
| Source markdown | [oacs-ai-taxonomy-v0-client-report.md](./oacs-ai-taxonomy-v0-client-report.md) |
| Illustrations | [images/](./images/) |
| OPMS / OACS background (IRSC) | [9.5_OHLMonitoring_v4.pdf](../../reference/9.5_OHLMonitoring_v4.pdf) |

Canonical Product-AI paths (PM report toolchain) remain under `~/Documents/product-ai/PRDs/OACS-MTR/`; the PDF and MD here are synced on each build for repo navigation.