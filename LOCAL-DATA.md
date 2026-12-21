# Local data & models (not in git)

`data/` (~55 GB) and `models/` (~13 GB) are **gitignored**. They are not pushed to GitHub.

## Restore from Gabriel PC

```bash
rsync -av gabriel_pc:/home/gabriel/mtr_demo/data/   ./data/
rsync -av gabriel_pc:/home/gabriel/mtr_demo/models/ ./models/
```

## This machine

Bulk was synced from `gabriel_pc:/home/gabriel/mtr_demo` on 2026-11-30 and placed under `./data/` and `./models/` after cloning `gc625-kodifly/mtr-oacs-k4436`.

Run the WebMMI from `./frontend/`: `npm install && npm run dev` (see [`frontend/README.md`](frontend/README.md)).  
ML scripts and docs: [`ai/README.md`](ai/README.md).