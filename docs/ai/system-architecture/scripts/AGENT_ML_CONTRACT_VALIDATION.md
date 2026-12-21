# Recursive ML contract validation (agent loop)

Use this when Appendix B must be **present**, **verbatim** (substantive), and **traceable** vs PS Q115388 Issue 2 Rev. 1.

## Each round (3 agents in parallel)

Launch three `Task` subagents (`generalPurpose` ×2, `explore` ×1) with the same scope every round until **all three report `## Status: PASS`** with **zero substantive** gaps/issues.

| Agent | `description` | Checks |
| ----- | ------------- | ------ |
| Coverage | ML contract coverage audit | Missing ML clause/bullet/annex vs PDF + `build_appendix_b.py` BODY |
| Verbatim | Verbatim ML wording audit | Requirement cells + annex prose vs `pdftotext` (ignore tags/highlights) |
| Structure | Appendix B structure audit | Wrong/duplicate subitems, BODY↔MD row count, broken tables |

**Ignore (not failures):** `[ML]`/`[Pipeline]` prefixes, “How to read”, synthetic Subitem IDs, figure-only footnotes, optional 3.1.1 strike-through if words match.

## After any FAIL

1. Fix `docs/ai/system-architecture/scripts/build_appendix_b.py` BODY and/or `render_appendix_item_subitem.py` (substantive only).
2. Regenerate: `python3 render_appendix_item_subitem.py`
3. `python3 validate_appendix_b.py` && `python3 audit_ml_coverage.py`
4. **Start next round** (increment round number in agent prompts).

## Stop condition

Two consecutive rounds where all three agents return **PASS** with empty substantive lists.

## Machine checks (between rounds)

```bash
cd docs/ai/system-architecture/scripts
python3 render_appendix_item_subitem.py
python3 validate_appendix_b.py
python3 audit_ml_coverage.py
```