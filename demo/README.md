# Demo (WebMMI prototype)

Local **OACS WebMMI** and deploy helpers. Production contract delivery will extend this; data and trained weights stay at repo root (`data/`, `models/` — see [`../LOCAL-DATA.md`](../LOCAL-DATA.md)).

| Path | Purpose |
|------|---------|
| [`app/`](app/README.md) | React + Express demo (verification, queue, dashboard, VLM/YOLO hooks) |
| [`deploy-local.sh`](deploy-local.sh) | Optional ML venv setup, catalog build, production build, single-port serve |
| [`app/Dockerfile`](app/Dockerfile) + [`../docker-compose.yml`](../docker-compose.yml) | API + built UI in one container (CPU only) |

```bash
cd demo/app && npm install && npm run dev
# or
bash demo/deploy-local.sh
```

`deploy-local.sh` defaults to **hot reload** on port **8787** (`tsx watch` + `vite build --watch`). One-shot prod build: `HOT_RELOAD=0 bash demo/deploy-local.sh`.

## Docker

From the repo root:

```bash
docker compose up --build -d     # build + start in the background
open http://localhost:8787       # UI and API on one port
docker compose logs -f app       # follow logs
docker compose down              # stop
```

- `./data` is mounted read-write (labels, catalog, `.browser.mp4` copies) and `./models` read-only. Neither is baked into the image.
- The app needs `data/curated/catalog/events.jsonl` to list any alarms; it starts with an empty queue without it.
- The port is published on `127.0.0.1` only. `OACS_BIND=0.0.0.0` shares it on the LAN (there is no login); `OACS_PORT=8788` changes the host port.
- CPU only: spark dual-head and OHL workers need the GPU / Python model environments, which are not in this image yet.

## Spark dual-head & alarm queue (operator notes)

- **Alarm queue** shows all catalog events except those with `metadata.in_alarm_queue === false` (set by **Replace** import). Use **Admin → Batch AI detection**, then **Import to alarm queue** to stage scores and narrow the demo sample (staging under `data/curated/catalog/alarm_queue_staging/`; live `spark_predictions.jsonl` updates on import).
- **Single-event spark** — Alarm Queue or Verification **Run spark detection** calls `POST /api/events/:id/run-spark-detection` and writes annotated JPGs under `data/curated/spark_frames/<event_id>/`.
- **VLM** is **AI Validation** only (secondary); it does not set queue tier labels or draw spark boxes.
- Spark worker env: same Python venv as OHL (`OHL_DETECT_PYTHON` / `SPARK_DETECT_SERVER_SCRIPT` in `demo/app/.env` — see `.env.example` when wired).

### Label Studio (incorrect detections)

- Create/update the **MTR_demo** project:  
  `.venv-labelstudio/bin/python ai/scripts/setup_labelstudio_mtr_demo_project.py`
- In the WebMMI, **Verification** and **Alarm Queue** include a project dropdown (default **MTR_demo**). Choice is remembered in the browser.
- Default **Label Studio** login (local): **oacs@local** / **oacs-local** (auto-created by `deploy-local.sh`). Override in `demo/app/.env`.