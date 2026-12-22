# OACS WebMMI — web client

The web client of the Overhead Line Alarm Classification System (OACS), for reviewing OPMS alarm media, capturing human verification
labels and **temporal arc annotations**, and presenting dashboards for false-alarm
reduction and model performance. Built to match the Kodifly Platform design language
(Ant Design Pro shell, brand `#1677FF`, Plus Jakarta Sans).

See [`../docs/prd.mdc`](../docs/prd.mdc) for the full product requirements.

## Architecture

```
frontend/            Vite + React + TypeScript + Ant Design (Pro) + Recharts
  src/
    AppShell.tsx     ProLayout side-nav shell + routing
    theme.ts         Mirrored @kodifly/design-tokens theme config
    api.ts           Typed API client (every call goes to the backend, /api/v1)
    access.ts        Typed API client for users, roles and connected systems
    pages/           Dashboard, AlarmQueue, Verification, ModelPerformance, Account;
                     under Admin: Admin (Data & training), Users, Roles, Systems
    components/      ArcTimeline (editor), StatCard, ListPage (a page that is one list)
  nginx/             nginx config for the Docker image (serves the build, forwards /api/v1)
  Dockerfile         the built client served by nginx (built by the root docker-compose.yml)
scripts/             (repo root) deploy-local.sh, reset-demo-v21-pipeline.sh, wait-batch-import.sh
backend/             (repo root) FastAPI: the API, including the demo routes under /api/v1
  src/oacs/api/demo/        events, review, AI runs, admin, training, uploads, exports, media
  src/oacs/services/demo/   the event store over the JSONL files, AI workers, retraining, uploads
```

The client used to live in `demo/app/client/`, next to an Express demo server in
`demo/app/server/`. That API now runs in the backend with the same request and response shapes,
under `/api/v1` and behind sign-in.

Data lives outside the app under the repo's `data/` tree:

- `data/raw/OneDrive_1_25-6-2026/` — original OPMS export (read-only source material).
- `data/curated/catalog/events.jsonl` — flat event catalog (built by the importer).
- `data/curated/labels/` — human labels, arc segments, comments, activity log (written by the UI).
- `data/curated/exports/` — generated CSV/JSONL exports.

The app uses a **catalog + labels** layout: media is streamed in place from the raw tree
via the API, never duplicated.

## Prerequisites

- Node.js 18+ (tested on Node 22), for the client
- The backend: Python 3.13, [uv](https://docs.astral.sh/uv/), PostgreSQL and Redis — see
  [`../backend/README.md`](../backend/README.md)
- `ffmpeg` / `ffprobe` on the backend's PATH (browser-safe re-encodes and detection clips)

## Setup

```bash
# build / refresh the event catalog from the raw OPMS tree
python3 ../ai/scripts/build_event_catalog.py

# backend: dependencies, migrations, a user
cd ../backend && cp -n .env.example .env && uv sync && uv run alembic upgrade head
uv run oacs create-user --username admin --display-name "OACS Admin" --role superadmin

# client
cd ../frontend && npm install
```

## Run (development)

```bash
# terminal 1, in backend/: the API on http://localhost:8000
uv run uvicorn oacs.main:create_app --factory --reload
# terminal 2, in frontend/: the web UI on http://localhost:5173
npm run dev
```

> Note: the dev server uses polling-based file watching because the host caps
> `fs.inotify.max_user_instances`. This is configured in `vite.config.ts`.

## Run (both at once)

Both at once, from the repo root: `bash scripts/deploy-local.sh` (optional ML venvs and the
catalog, then the backend and this dev server with hot reload; `HOT_RELOAD=0` starts the Docker
stack instead). See [Docker](#docker) below for the built client behind nginx.

## Sign-in

Sign-in is the backend's session API: `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`
and `GET /api/v1/auth/me`, with an httpOnly `oacs_session` cookie scoped to `/api`. Every
other API route needs it too (the media routes also accept a signed link).

In development the browser calls the backend directly at `VITE_OACS_API_URL` (default
`http://localhost:8000`). The backend is another origin there, so:

- its `OACS_CORS_ORIGINS` must include the page's origin (`http://localhost:5173` by default);
- the page and the backend must be on the same site, both `localhost` or the same host name.
  The session cookie is `SameSite=strict`, so if one is `localhost` and the other `127.0.0.1`
  (or a LAN address), the browser does not send it and every call returns 401.

In Docker, nginx serves the page and the API on one origin, so neither applies.

The MMI counts down to `session.ends_at`, warns two minutes before the end, and returns to the
sign-in page when the session ends.

## Demo queue commands

```bash
# in backend/
uv run oacs demo sync-queue            # put the five demo samples in the alarm queue
uv run oacs demo clear-queue           # take every event out of the alarm queue
uv run oacs demo validate-detections   # reset the queue, then check each sample's detections
```

`bash scripts/reset-demo-v21-pipeline.sh` (from the repo root) clears the five demo samples'
detections, re-bakes their overlays, detects them again and syncs the queue.

## Key API endpoints

All under `/api/v1`, all needing sign-in.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/events` | Filter/sort/paginate the queue |
| GET | `/events/:id` | Single event (catalog + labels + prediction) |
| POST | `/events/:id/verdict` | Mark one AI detection correct or incorrect |
| PUT | `/events/:id/label` | Save clip-level human label |
| PUT | `/events/:id/segments` | Save arc time-range segments |
| POST | `/events/:id/comments` | Add a review comment |
| GET | `/stats` | Dashboard aggregations |
| GET | `/model-performance` | Confusion matrix / F1 / disagreements |
| GET | `/media?path=...` | Range-aware media streaming (mp4/jpg) |
| GET | `/issues` | Bad-media report |
| GET | `/activity` | Activity log |
| POST | `/admin/rescan` | Rebuild the catalog from raw media |
| GET | `/exports/:name` | Download `arc_segments.jsonl`, `true_arc_clips.csv`, `human_labels.csv`, `training_manifest.jsonl` |

The OPMS alarms API (`/alarms`, `/alarms/filters`, `/alarms/:id`, `/media/:id/content`) is
described in the backend's README.

## Demo classifier

`demo-rules-v1` is a deterministic, rules-based placeholder that uses the folder
**context** as an input feature (not ground truth). It produces conservative
`Likely False Positive - <context>` predictions, flags a minority as
`Likely True Arc`, and marks incomplete media as `Uncertain`. Predictions are
clearly separated from human labels throughout the UI. TP/FP/FN/TN are computed
**only** by comparing predictions against human labels — never assigned by hand.

## Verification workflow

1. Open an event from the Alarm Queue.
2. Synchronized left/right clips share one playhead and timeline.
3. Drag on the timeline (or use `i`/`o`, `[`/`]`) to mark arc ranges; drag handles to fine-tune.
4. Select a clip-level label and Save. Labels + segments persist to `data/curated/labels/`.
5. Dashboard and Model Performance update from the saved labels.

Keyboard: `Space` play/pause · `i` / `[` mark in · `o` / `]` mark out.

## Docker

From the repo root:

```bash
docker compose up --build -d                  # build + start in the background
docker compose run --rm migrate               # once, and after new migrations
docker compose exec api oacs create-user --username admin --display-name "OACS Admin" --role superadmin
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