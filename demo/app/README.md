# OACS Demo — Overhead Line Alarm Classification System

A demo web application for reviewing OPMS alarm media, capturing human verification
labels and **temporal arc annotations**, and presenting dashboards for false-alarm
reduction and model performance. Built to match the Kodifly Platform design language
(Ant Design Pro shell, brand `#1677FF`, Plus Jakarta Sans).

See [`../../docs/prd.mdc`](../../docs/prd.mdc) for the full product requirements.

## Architecture

```
demo/app/
  server/            Express + TypeScript API (catalog, labels, media streaming)
    config.ts        Paths, ports, label vocabulary
    types.ts         Shared types
    model.ts         Deterministic demo classifier (demo-rules-v1)
    store.ts         In-memory store + JSONL persistence
    analytics.ts     Dashboard + model-performance aggregations
    exports.ts       CSV / JSONL export generation
    index.ts         Routes + range-aware media streaming
  client/            Vite + React + TypeScript + Ant Design (Pro) + Recharts
    src/
      AppShell.tsx   ProLayout side-nav shell + routing
      theme.ts       Mirrored @kodifly/design-tokens theme config
      api.ts         Typed API client
      pages/         Dashboard, AlarmQueue, Verification, ModelPerformance, Admin
      components/    ArcTimeline (editor), StatCard
```

Data lives outside the app under the repo's `data/` tree:

- `data/raw/OneDrive_1_25-6-2026/` — original OPMS export (read-only source material).
- `data/curated/catalog/events.jsonl` — flat event catalog (built by the importer).
- `data/curated/labels/` — human labels, arc segments, comments, activity log (written by the UI).
- `data/curated/exports/` — generated CSV/JSONL exports.

The app uses a **catalog + labels** layout: media is streamed in place from the raw tree
via the API, never duplicated.

## Prerequisites

- Node.js 18+ (tested on Node 22)
- Python 3.8+ (for the catalog importer)
- `ffprobe` is optional (only used for ad-hoc inspection, not at runtime)

## Setup

```bash
# from demo/app/
npm install
npm --prefix client install

# build / refresh the event catalog from the raw OPMS tree
python3 ../../ai/scripts/build_event_catalog.py
```

## Run (development)

```bash
npm run dev
```

- API: http://localhost:8787
- Web UI (Vite dev server, proxies `/api` → 8787): http://localhost:5173

> Note: the dev servers use polling-based file watching because the host caps
> `fs.inotify.max_user_instances`. This is configured in `client/vite.config.ts`.

## Run (production-style)

```bash
npm run build:client     # outputs client/dist
npm start                # Express serves the API + the built SPA on :8787
```

## Sign-in

The MMI uses the OACS backend's session API (`POST /api/v1/auth/login`, `POST /api/v1/auth/logout`,
`GET /api/v1/auth/me`). The session is an httpOnly `oacs_session` cookie scoped to `/api`; every
other `/api` route here returns 401 without a live session.

| Variable | Default | Purpose |
| --- | --- | --- |
| `OACS_BACKEND_URL` | unset | The FastAPI backend, e.g. `http://127.0.0.1:8000`. Set: `/api/v1/*` is passed through to it and it owns users and sessions (create users with `uv run oacs create-user`). Unset: local mode, below. |
| `OACS_USER` / `OACS_PASSWORD` | `oacs` / `oacs` | Local mode only: the single account. |
| `OACS_SESSION_IDLE_TIMEOUT_MINUTES` / `OACS_SESSION_MAX_AGE_MINUTES` | 30 / 60 | Local mode only; in backend mode the backend's settings apply. |
| `OACS_SESSION_COOKIE_NAME` | `oacs_session` | Must match the backend's. |
| `OACS_MEDIA_TOKEN` | unset | Lets scripts fetch `/api/media` with `Authorization: Bearer <token>` instead of a session. |

In backend mode, run the backend's uvicorn with `--proxy-headers --forwarded-allow-ips 127.0.0.1` so
the sign-in log records the browser's address rather than this server's. Outside localhost, serve
the MMI over HTTPS: the backend marks the cookie `Secure` everywhere but local and test.

The MMI counts down to `session.ends_at`, warns two minutes before the end, and returns to the
sign-in page when the session ends.

## Key API endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/events` | Filter/sort/paginate the queue |
| GET | `/api/events/:id` | Single event (catalog + labels + prediction) |
| PUT | `/api/events/:id/label` | Save clip-level human label |
| PUT | `/api/events/:id/segments` | Save arc time-range segments |
| POST | `/api/events/:id/comments` | Add a review comment |
| GET | `/api/stats` | Dashboard aggregations |
| GET | `/api/model-performance` | Confusion matrix / F1 / disagreements |
| GET | `/api/media?path=...` | Range-aware media streaming (mp4/jpg) |
| GET | `/api/issues` | Bad-media report |
| GET | `/api/activity` | Activity log |
| POST | `/api/admin/rescan` | Rebuild the catalog from raw media |
| GET | `/api/exports/:name` | Download `arc_segments.jsonl`, `true_arc_clips.csv`, `human_labels.csv`, `training_manifest.jsonl` |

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
