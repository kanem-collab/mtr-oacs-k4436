# Demo (WebMMI prototype)

Local **OACS WebMMI** and deploy helpers. Production contract delivery will extend this; data and trained weights stay at repo root (`data/`, `models/` — see [`../LOCAL-DATA.md`](../LOCAL-DATA.md)).

| Path | Purpose |
|------|---------|
| [`app/`](app/README.md) | React + Express demo (verification, queue, dashboard, VLM/YOLO hooks) |
| [`deploy-local.sh`](deploy-local.sh) | Optional ML venv setup, catalog build, production build, single-port serve |

```bash
cd demo/app && npm install && npm run dev
# or
bash demo/deploy-local.sh
```