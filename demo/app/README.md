# OACS Demo — Overhead Line Alarm Classification System

A demo web application for reviewing OPMS alarm media, capturing human verification
labels and **temporal arc annotations**, and presenting dashboards for false-alarm
reduction and model performance. Built to match the Kodifly Platform design language
(Ant Design Pro shell, brand `#1677FF`, Plus Jakarta Sans).

See [`../../docs/prd.mdc`](../../docs/prd.mdc) for the full product requirements.

## Architecture

```
demo/app/
  client/            Vite + React + TypeScript + Ant Design (Pro) + Recharts
    src/
      AppShell.tsx   ProLayout side-nav shell + routing
      theme.ts       Mirrored @kodifly/design-tokens theme config
      api.ts         Typed API client (every call goes to the backend, /api/v1)
      pages/         Dashboard, AlarmQueue, Verification, ModelPerformance, Admin
      components/    ArcTimeline (editor), StatCard
  nginx/             nginx config for the Docker image (serves the build, forwards /api/v1)
  scripts/           reset-demo-v21-pipeline.sh (uses the backend CLI: oacs demo ...)
backend/             (repo root) FastAPI: the API, including the demo routes under /api/v1
  src/oacs/api/demo/        events, review, AI runs, admin, training, uploads, exports, media
  src/oacs/services/demo/   the event store over the JSONL files, AI workers, retraining, uploads
```

The demo API used to be an Express server in `demo/app/server/`; it now runs in the backend
with the same request and response shapes, under `/api/v1` and behind sign-in.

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
  [`../../backend/README.md`](../../backend/README.md)
- `ffmpeg` / `ffprobe` on the backend's PATH (browser-safe re-encodes and detection clips)

## Setup

```bash
# build / refresh the event catalog from the raw OPMS tree
python3 ../../ai/scripts/build_event_catalog.py

# backend: dependencies, migrations, a user
cd ../../backend && cp -n .env.example .env && uv sync && uv run alembic upgrade head
uv run oacs create-user --username admin --display-name "OACS Admin"

# client
cd ../demo/app && npm --prefix client install
```

## Run (development)

```bash
# terminal 1, in backend/: the API on http://localhost:8000
uv run uvicorn oacs.main:create_app --factory --reload
# terminal 2, in demo/app/: the web UI on http://localhost:5173
npm run dev
```

> Note: the dev server uses polling-based file watching because the host caps
> `fs.inotify.max_user_instances`. This is configured in `client/vite.config.ts`.

## Run (Docker)

From the repo root, `docker compose up --build -d` runs the backend stack and the built client
behind nginx on http://localhost:8080. See [`../README.md`](../README.md#docker).

## Sign-in

Sign-in is the backend's session API: `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`
and `GET /api/v1/auth/me`, with an httpOnly `oacs_session` cookie scoped to `/api`. Every
other API route needs it too (the media route also accepts `OACS_MEDIA_TOKEN`, for Label Studio).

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

`npm run demo:sync-queue`, `demo:clear-queue`, `demo:validate-detections` and
`demo:reset-and-queue` in `demo/app/` run the same.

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
