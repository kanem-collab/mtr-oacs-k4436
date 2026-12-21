# Demo (WebMMI prototype)

Local **OACS WebMMI** and deploy helpers. Production contract delivery will extend this; data and trained weights stay at repo root (`data/`, `models/` — see [`../LOCAL-DATA.md`](../LOCAL-DATA.md)).

| Path | Purpose |
|------|---------|
| [`app/`](app/README.md) | React web client (verification, queue, dashboard, admin). Its API is the FastAPI backend in [`../backend/`](../backend/README.md) |
| [`deploy-local.sh`](deploy-local.sh) | Optional ML venv setup and catalog build, then the backend + Vite dev server (hot reload), or the Docker stack |
| [`app/Dockerfile`](app/Dockerfile) + [`../docker-compose.yml`](../docker-compose.yml) | The built client served by nginx, in front of the backend stack |

```bash
# backend (API on :8000) — see backend/README.md for PostgreSQL, Redis and backend/.env
cd backend && uv sync && uv run alembic upgrade head && uv run uvicorn oacs.main:create_app --factory --reload
# web client (http://localhost:5173), in a second terminal
cd demo/app/client && npm install && npm run dev
# or both at once
bash demo/deploy-local.sh
```

`deploy-local.sh` defaults to **hot reload** (backend on :8000, client on :5173). `HOT_RELOAD=0 bash demo/deploy-local.sh` starts the Docker stack instead.

## Docker

From the repo root:

```bash
docker compose up --build -d                  # build + start in the background
docker compose run --rm migrate               # once, and after new migrations
docker compose exec api oacs create-user --username admin --display-name "OACS Admin"
open http://localhost:8080                    # nginx: the UI, with /api/v1 forwarded to the backend
docker compose logs -f api web                # follow logs
docker compose down                           # stop (add -v to delete the database)
```

- The backend (API, Celery worker and beat, PostgreSQL, Redis) comes from `backend/docker-compose.yml`; `backend/docker-compose.demo-data.yml` mounts `./data` read-write and `./models`, `./ai`, `./datasets` read-only into the API container. Nothing is baked into the images.
- The app needs `data/curated/catalog/events.jsonl` to list any alarms; it starts with an empty queue without it.
- Ports are published on `127.0.0.1` only. `OACS_BIND=0.0.0.0` shares the web port on the LAN; `OACS_PORT` changes it (default 8080); `OACS_API_PORT`, `OACS_DB_PORT`, `OACS_REDIS_PORT` change the backend's.
- Sign-in is required. The stack runs with `OACS_ENVIRONMENT=local`, so the session cookie works over plain HTTP; any other environment marks it `Secure` and needs HTTPS in front of nginx (or `OACS_SESSION_COOKIE_SECURE=false`, for testing only).
- CPU only: spark dual-head and OHL workers need the GPU / Python model environments, which are not in the images yet.

## Spark dual-head & alarm queue (operator notes)

- **Alarm queue** shows all catalog events except those with `metadata.in_alarm_queue === false` (set by **Replace** import). To reset it to the five demo samples: **Admin** or `cd backend && uv run oacs demo sync-queue`. Use **Admin → Batch AI detection**, then **Import to alarm queue** to stage scores and narrow the demo sample (staging under `data/curated/catalog/alarm_queue_staging/`; live `spark_predictions.jsonl` updates on import).
- **Single-event spark** — Alarm Queue or Verification **Run spark detection** calls `POST /api/v1/events/:id/run-spark-detection` and writes annotated JPGs under `data/curated/spark_frames/<event_id>/`.
- **VLM** is **AI Validation** only (secondary); it does not set queue tier labels or draw spark boxes.
- Spark worker env: same Python venv as OHL (`OACS_OHL_DETECT_PYTHON`, `OACS_SPARK_DETECT_PYTHON`, `OACS_SPARK_DUALHEAD_WEIGHTS` in `backend/.env` — see `backend/.env.example`).

### Label Studio (incorrect detections)

- Create/update the **MTR_demo** project:  
  `.venv-labelstudio/bin/python ai/scripts/setup_labelstudio_mtr_demo_project.py`
- In the WebMMI, **Verification** and **Alarm Queue** include a project dropdown (default **MTR_demo**). Choice is remembered in the browser.
- Default **Label Studio** login (local): **oacs@local** / **oacs-local** (auto-created by `deploy-local.sh`). Label Studio settings (`OACS_LABEL_STUDIO_*`) are in `backend/.env`.