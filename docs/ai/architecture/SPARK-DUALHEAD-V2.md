# Spark Dual-Head Model (v2.1) — Architecture

![Spark dual-head v2.1 architecture](spark-dualhead-v2.1.svg)

## The idea

We don't have enough per class data, but we do have enough combined spark data (~300 ish). So it's more sensible to detect a spark first generally, then classify what spark it is, rather than independently detect the 3 sparks as 3 different things.

## How it works — one network, two heads for spark detection

- **Head 1: "is there a spark here?"** — single class, trained on all ~300 boxes combined
- **Head 2:** looks at just the detected crop, says which type — normal / spark / excessive

So each detection now carries two confidences:

- `Base spark - 0.65, Excessive spark 0.97` = 65% sure it's a spark, 97% sure it's excessive
- **Before:** if it couldn't decide the type, the whole detection scored low and got thrown out
- **Now:** indecision only hits the tier label, not the detection

## Early numbers (unseen clips)

- tier correct **~84%** of the time
- still false alarms on bright outdoor scenes, dim sparks are hard — next round of work

## On the false alarms — actually expected

- most of our labelled data is night/tunnel, where "bright glow" reliably means spark — in daylight that shortcut produces false alarms on bright sky and bloomed frames
- **this is expected at our current data level**, not a regression — the old model false-alarms on the same clips too, just less confidently
- **the 10 false-positive taxonomy classes (Sky, Glare / reflection, Lighting, Building, ...) will take care of this in the next training batch** — they give the tier head the negatives it needs to reject bright-but-not-spark crops, via a "not a spark" reject output

## Artifacts

- Code: `ai/pipeline/train/spark_dualhead.py` (self-contained, documented)
- Train: `python -m ai.pipeline train spark-dualhead`
- Weights: `ai/models/spark-dualhead-yolo/v2.1/dualhead.pt`
- Demos: `ai/models/demos/model_yolo_v2.1/`
- Runs in parallel with the OHL branch (`ohl-structure-yolo`, nc=2: section insulator + neutral section)

## Next (v2.2)

- tier-head reject output trained on the 10 FP taxonomy classes (kills the confident tier labels on false positives)
- next training batch: FP-class negatives + more daytime spark clips + more dim/normal spark labels
- temporal hysteresis on the score trace for duration classes 8/9 and dim-arc rescue
