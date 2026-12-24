# OACS backend

The main backend of the Overhead Line Alarm Classification System: the API behind the Web MMI,
OPMS collection, ML-service integration and the external API.
Design: [`docs/architecture/web-mmi-and-backend-architecture.md`](../docs/architecture/web-mmi-and-backend-architecture.md).

**Stack:** Python 3.13 · FastAPI · SQLAlchemy 2 (async) + asyncpg · PostgreSQL · Alembic ·
Celery + Redis (background jobs) · WebSockets · uv

## Getting started

Prerequisites: [uv](https://docs.astral.sh/uv/) (`brew install uv`) and Docker.

```bash
cd backend
cp .env.example .env                 # then set the two database passwords in it
uv sync                              # creates .venv with app + dev dependencies
docker compose up -d db redis        # PostgreSQL on :5432, Redis on :6379
uv run alembic upgrade head          # apply migrations
uv run uvicorn oacs.main:create_app --factory --reload
uv run celery -A oacs.jobs.app worker --loglevel=INFO       # second terminal
uv run celery -A oacs.jobs.app beat --loglevel=INFO         # third, only for schedules
```

Create the first account (there is no default one). The password is asked for twice. Without
`--role` the account can sign in but do nothing:

```bash
uv run oacs create-user --username admin --display-name "OACS Admin" --role superadmin
```

Load demo alarms, so the queue has data before OPMS access arrives (see Alarms and media):

```bash
uv run oacs seed-alarms              # the demo catalog in ../data, with its video and images
uv run oacs seed-alarms --dummy 200  # or 200 made-up alarms without files, if there is no data/
```

Open http://localhost:8000/docs for the interactive API docs.

To run everything in containers instead: `docker compose up --build`.

### Passwords and keys

Nothing secret is in the code or the compose files. Every setting can come from an `OACS_*`
variable, `backend/.env` (development only, never committed), or a file in `/run/secrets` named
after the variable in lower case, which is how a secrets store hands values to a container. With
`OACS_ENVIRONMENT=staging` or `production` the backend does not start with a missing or
well-known database password.

A Docker database made before `OACS_DB_PASSWORD` existed has the password `oacs`: set that first,
so the stack starts. To change a password, keeping the data, run
`docker compose exec db psql -U oacs -c '\password oacs'`, then put the new one in `.env` and
recreate the containers.

## Everyday commands

| Task | Command |
| ---- | ------- |
| Run tests | `uv run pytest` |
| Tests with coverage | `uv run pytest --cov=oacs` |
| Tests against PostgreSQL | `docker compose exec db createdb -U oacs oacs_test` once, then `OACS_TEST_DATABASE_URL=postgresql+asyncpg://oacs:<password>@localhost:5432/oacs_test uv run pytest`. Tests marked `db` are skipped without it. The database is wiped on each run. |
| Lint | `uv run ruff check .` |
| Format | `uv run ruff format .` |
| Type check | `uv run mypy src` |
| New migration | `uv run alembic revision --autogenerate -m "add alarms"` |
| Apply migrations | `uv run alembic upgrade head` |
| Run a worker | `uv run celery -A oacs.jobs.app worker --loglevel=INFO` |
| Run the scheduler | `uv run celery -A oacs.jobs.app beat --loglevel=INFO` |
| See running jobs | `uv run celery -A oacs.jobs.app inspect active` |
| Add a dependency | `uv add <package>` (dev only: `uv add --dev <package>`) |

## Layout

```
backend/
  alembic/              database migrations (versions/ holds one file per change)
  src/oacs/
    main.py             create_app(): middleware, routers, startup and shutdown
    settings.py         configuration from OACS_* environment variables
    core/               infrastructure only: db, errors, logging, request IDs, events, realtime,
                        media storage, HTTP byte ranges
    jobs/               Celery app and schedule, worker DB sessions, an example job
    models/             database tables, one package per domain, one file per table
    schemas/            Pydantic request and response models, one package per domain
    services/           business rules and transactions, one package per domain
    api/                routes: one package per domain, plus /health, /api/v1/ws, router, deps
    tasks/              background jobs, one file per domain
  tests/
```

### Adding a domain

Code is grouped by layer, then by domain. Each domain maps to a sub-system in the architecture
doc (auth, verification, dashboard, notifications, data_io, opms, ml, config) and uses the same
name in every layer:

```
models/verification/      SQLAlchemy tables, one file per table (alarm.py, label.py ...)
schemas/verification/     Pydantic request and response models
services/verification/    business rules and transactions
api/verification/         routes: HTTP in and out only, no business rules
  __init__.py             router = APIRouter(prefix="/alarms", tags=["verification"])
  alarms.py               one file per resource, each with its own router
tasks/verification.py     background jobs (optional)
```

1. Include each route file's router in `api/<domain>/__init__.py`, and mount the domain's
   router in `src/oacs/api/router.py`.
2. Import the domain's models package in `load_all_models()` in `src/oacs/models/__init__.py`,
   then autogenerate a migration and review it.
3. If it has jobs, add `oacs.tasks.<domain>` to `TASK_MODULES` in `src/oacs/jobs/app.py`.
4. A domain never queries another domain's tables; call that domain's service instead. The
   folders do not enforce this, so check it in review.

## Background jobs

Jobs run on [Celery](https://docs.celeryq.dev/) with Redis as the broker. The API only queues
jobs; **workers** run them, and **beat** (one copy only) queues the recurring ones.

```python
# tasks/reports.py
import asyncio

from oacs.jobs.app import celery_app
from oacs.jobs.db import job_session


@celery_app.task(
    name="reports.build_day", autoretry_for=(OSError,), retry_backoff=True, max_retries=3
)
def build_day(line: str, operating_day: str) -> None:
    asyncio.run(_build_day(line, operating_day))


async def _build_day(line: str, operating_day: str) -> None:
    async with job_session() as session:
        ...
```

- **Queue a job** from async code with `await enqueue(build_day, line="tml", operating_day="2026-12-16")`
  (`from oacs.jobs.app import enqueue`). It returns the job ID and does not block the event loop.
- **Recurring jobs** go in `beat_schedule` in `src/oacs/jobs/app.py` (Hong Kong time).
- **Tasks are synchronous.** Run async code with `asyncio.run(...)` and use `job_session()`,
  which does not pool connections, because each `asyncio.run` has a new event loop.
- **Give each job a stable `name`.** Queued jobs are stored by name, so renaming a function must
  not orphan them.
- **Make jobs idempotent.** Jobs are acknowledged only after they finish (`acks_late`), so a job
  whose worker crashed runs again.
- **Pass IDs, not objects.** Arguments are JSON; pickle is disabled.
- **Results are off by default.** Record outcomes in the database; opt in with
  `ignore_result=False` if you need `AsyncResult`.
- **Long jobs:** the default time limit is 30 minutes (soft) and 35 (hard). Override per task, and
  keep jobs shorter than Redis's `visibility_timeout` (2 hours).
- **In tests**, patch `task.apply_async` (see `tests/test_jobs.py`); no broker needed.

## Real-time updates (WebSocket)

The Web MMI connects to `ws://<host>/api/v1/ws` and receives JSON events:
`{"type": "examples.echo", "data": {...}, "occurred_at": "..."}`.

Publish from any service or job, in the same transaction as the change:

```python
from oacs.core.events import Event, publish

await publish(session, Event(type="alarm.labelled", data={"alarm_id": 42}))
```

- Events go through Postgres `NOTIFY` and are delivered only if the transaction commits. Every API
  copy relays them to its own clients, so this works with several API copies and from workers.
- **Send IDs, not records** (the limit is about 8 KB). Clients fetch details through the API, which
  applies permissions.
- The handshake checks `Origin` against `OACS_CORS_ORIGINS`.
- Clients must be signed in, and receive only the events their permissions allow. List each new
  kind of event in `services/auth/permissions.py`; an unlisted one reaches nobody. Permissions are
  read when the socket connects, so a role change applies at the next connection.

## Authentication

Sign-in uses server-side sessions in an `HttpOnly`, `SameSite=Strict` cookie scoped to `/api`.
The browser never sees the token, and nothing goes in `localStorage`.

| Endpoint | |
| -------- | - |
| `POST /api/v1/auth/login` | `{"username", "password"}`. Sets the cookie; returns the user and when the session ends. 401 wrong credentials, 423 locked, 403 disabled. |
| `POST /api/v1/auth/logout` | Ends the session and clears the cookie. |
| `PUT /api/v1/auth/password` | `{"current_password", "new_password"}`. Changes your own password. Wrong guesses count towards the lockout. |
| `GET /api/v1/auth/me` | The user and `session.ends_at`. Call it once on load and count down locally: every authenticated call counts as activity. |

- A session ends after 30 minutes idle or 60 minutes in total (`OACS_SESSION_*`), and on
  sign-out. Five failed sign-ins lock the account for 15 minutes (`OACS_LOGIN_*`).
- **Every route needs a signed-in user** unless it is mounted on `public` in
  `src/oacs/api/router.py`. Mount new domains on `protected`. To know who is calling, take
  `auth: CurrentAuth` (from `oacs.api.deps`).
- The WebSocket checks the same cookie at the handshake and closes at the session's maximum age.
- Every sign-in, failure, lockout, sign-out and expiry is written to `auth_events`.
- A nightly job (`auth.purge_expired`, 03:15 Hong Kong time, run by beat) deletes sessions
  that ended over 30 days ago (`OACS_SESSION_RETENTION_DAYS`) and sign-in log rows past 180 days.
- Someone with a temporary password (`must_change_password`: set by an administrator, or by
  `create-user --must-change-password`) gets 403 `password_change_required` from everything but
  `/auth/me`, `/auth/password` and `/auth/logout` until they change it.
- Disabling or deleting an account, or resetting its password, ends all its sessions. Changing
  your own password ends your other ones. An open WebSocket is rechecked every minute, so it
  closes, or follows a role change, within that time.
- Not yet: rate limiting per user.

### Roles and permissions

Routes check a **permission** (`alarms.review`, `ml.train` ...), never a role. A role is a set of
permissions; a user can hold several, and they add up. The permissions are in
`services/auth/permissions.py`. Changes apply from the user's next request; without the
permission it answers 403 `permission_denied`.

| Role | |
| ---- | - |
| `superadmin` | Every permission. For support and recovery: the database refuses to change or delete it, and the last active one cannot lose it. |
| `admin` | Everything except `demo.maintain` (reset, clear, reload and rescan the demo data). |
| `ml_engineer` | Review alarms; run and train models; import and export data; see the activity log. |
| `maintenance_engineer` | Review alarms; export data; see AI and retraining status and the activity log. |
| `operator` | Review alarms; see the dashboards. |
| `viewer` | See alarms and dashboards. |

All but `superadmin` follow Appendix B of the architecture document, a proposal until the Engineer
approves it. Its rows for screens not built yet have no permission yet; add one with each screen.

```bash
uv run oacs grant-role --username jdoe --role superadmin
uv run oacs revoke-role --username jdoe --role superadmin
```

- The migration gives `admin` to every account that already exists. Make the first superadmin
  with `grant-role`.
- **Every route on `protected` needs a permission**: `dependencies=[require_permission(...)]` on
  the route or its router. A test fails if one is missing.
- A new permission also needs a migration that adds it to `permissions` and to `superadmin`.
- **Managing roles:** `GET/POST /api/v1/roles`, `GET/PATCH/DELETE /api/v1/roles/{code}` and
  `GET /api/v1/permissions`, with `roles.manage` (`users.manage` can read both, `systems.manage`
  the permissions). Nobody can create or change a role that has a
  permission they lack themselves. Default roles can be changed but not deleted, and a role
  someone holds cannot be deleted.
- **Lines.** `uv run oacs set-lines --username jdoe --lines tml tcl` sets the lines a user covers
  (`--lines` alone clears them; the lines must exist, see `seed-alarms`). The Alarm Queue starts
  filtered to them. It is a default, not a limit: users can still open other lines, and someone
  without lines starts with all. Waiting on MTR for which staff cover each line.
- **Managing users:** `/api/v1/users` lists, creates, edits, disables and deletes accounts, sets
  their roles and lines, and resets passwords, with `users.manage`. You can only act on someone
  whose permissions you all hold yourself, so an `admin` cannot touch a `superadmin` or make one.
  New and reset passwords are temporary (`must_change_password`).
- **Single sign-on** (optional, off by default) works with any OpenID Connect provider: set
  `OACS_SSO_ISSUER`, `OACS_SSO_CLIENT_ID`, `OACS_SSO_CLIENT_SECRET` and `OACS_SSO_REDIRECT_URL`,
  and the sign-in page offers it next to the password form. The provider only says who someone
  is: an administrator must already have created the account, with the same email
  (`OACS_SSO_USER_CLAIM`), and gives it its roles. Signing out ends the OACS session only, not
  the provider's. MTR has not named its provider yet, so this has only met a test one.
- **Connected systems** (ML service, OPMS connector, Data Studio) call the API with their own key,
  `Authorization: Bearer oacs_...`, not a person's account. `/api/v1/systems` registers them and
  makes and revokes keys, with `systems.manage`. Each system has only the permissions it is given,
  which can never include managing users, roles or systems. Keys expire (a year by default), are
  stored as a digest, and are shown once. To replace one, make the new key, change the system
  over, then revoke the old one. Rate limits and approved views for them are not built yet.
- Not yet: the screens to manage users, roles and connected systems. Operators cannot see the activity log until it can show them
  only their own entries.

## Alarms and media

Tables: `lines` and `trains` (a line can have several monitored trains), `alarms` (one row per
OPMS alarm, fields from the NANNAR openAPI v1.5) and `media_files` (where each clip and image is
stored). The migration creates them empty.

| Endpoint | |
| -------- | - |
| `GET /api/v1/alarms` | The queue, newest first. Filters: `line`, `train`, `from`/`to` (operating days, inclusive), `track`, `fault_type`, `fault_section`, `grade`, `context_label`, `status`, `media_complete`; repeat one to match any of several values. `limit` (default 50, at most 200) and `cursor` (the previous page's `next_cursor`). |
| `GET /api/v1/alarms/filters` | The values each filter can take, for dropdowns. |
| `GET /api/v1/alarms/{alarm_id}` | One alarm with all its fields and files. |
| `POST /api/v1/alarms/{alarm_id}/media` | Adds a JPEG or MP4 (`file`, `camera`) that the alarm lacks; 409 if it has one. Needs `data.import`. |
| `GET /api/v1/media/{media_id}/content` | Streams a file. Supports `Range` (206/416), so `<video>` can seek. |

- **Writing alarms:** the demo data goes through `upsert_alarm()` in
  `services/alarms/ingest.py`. Importing the same (source, line, alarm ID) again updates the row,
  replaces its files, and never changes `verification_status`. The OPMS connector uses
  `upsert_records()`, which saves many at once and leaves the files alone.
- **Demo data:** `oacs seed-alarms` writes `source = 'demo'` rows. From the catalog it keeps the
  real event IDs, dates, location types and files, and makes up the OPMS fields (the catalog has
  none) from a generator seeded with the event ID, so every machine gets the same data. Undated
  events are skipped. `--reset` deletes all demo alarms first; `--seed N` changes the made-up
  values. The operating day assumes a 01:00 cut-off until MTR confirms each line's.
- **Files** are read through `core/storage.py` by key, never by path. Keys are relative to
  `OACS_MEDIA_ROOT` (default `../data`, for running from `backend/`). Moving to S3 will be a new
  storage class chosen by settings.
- **Links to files** in alarm responses are signed with `OACS_MEDIA_SIGNING_KEY` and open that one
  file for 5 to 10 minutes (`OACS_MEDIA_LINK_MINUTES`). They are only given to callers with
  `alarms.view`, and are the same for a few minutes so the browser can cache. Without a live link
  the route checks the session as usual. A link keeps working until it expires, even if its user
  signs out.
- **Chainage** is the last station's midpoint plus or minus the distance from it, in metres
  (`services/alarms/chainage.py`). The midpoints come from MTR's equipment mapping table; the
  direction is read from the two stations. It stays empty if a value is missing or the distance
  goes past the next station. NANNAR has not confirmed that OPMS measures from the midpoint.
- **Nearest equipment** is the closest section insulator, neutral section or overlap on the same
  track, with its distance (`services/alarms/equipment.py`). It is not the cause of the alarm: the
  chainage may be off, and MTR has not said how close counts as a match.
- **Not yet:** labels and verdicts.

### Station chainages and equipment

```bash
curl -O https://opendata.mtr.com.hk/data/mtr_lines_and_stations.csv  # station codes and names
uv run oacs import-chainages --line tml --file "<MTR's mapping table>.xlsx" --stations mtr_lines_and_stations.csv
uv run oacs import-equipment --line tml --file "<MTR's mapping table>.xlsx"
```

Each replaces what the line had, works out where its alarms are again, and lists rows to check
with MTR. MTR's table is not public: keep it out of the repository.

### Collecting from OPMS

`services/opms/` reads NANNAR's openAPI. Set `OACS_OPMS_BASE_URL` (ask the team for the
address), `OACS_OPMS_USERNAME` and `OACS_OPMS_PASSWORD`, and set the line up once. Every command can
be run again: records are updated, and files we have are not fetched twice.

```bash
uv run oacs set-line --code tml --name "Tuen Ma Line" --opms-line tml2 --trains T27 --cutoff 01:00
uv run oacs opms-ingest --line tml --from 2026-12-01 --to 2026-12-15 --no-media  # history, records only
uv run oacs opms-media --line tml --from 2026-12-01 --to 2026-12-15 --limit 50   # then some files
uv run oacs opms-collect --line tml --day 2026-12-15   # one operating day, compared with OPMS
```

- **Records are quick, files are slow:** about 1,000 records in 9 seconds, but over 2 minutes for
  the four files of one alarm. So they are separate steps, and files come most serious alarm first.
  OPMS sends about 50 KB/s per connection, so files of 8 alarms are fetched at a time:
  `OACS_OPMS_DOWNLOAD_WORKERS`, or `--workers` for one command.
- **Every day:** name the lines in `OACS_OPMS_COLLECT_LINES`, for example `["tml"]`, and run a worker
  and beat. Each hour the worker collects the finished operating days of the last week that are not
  complete; twice an hour it fetches files for 20 minutes. The worker needs the same
  `OACS_MEDIA_ROOT` as the API. Off by default. A day without alarms is asked about again once a
  day, in case OPMS was late. Downloads stop while the disk has less than
  `OACS_OPMS_MIN_FREE_BYTES` free (2 GB).
- **`collection_runs`** has a row per attempt: alarms at OPMS and here, what went wrong, and the
  video clips against `OACS_OPMS_DAILY_CLIP_MINIMUM` (800).
- **Files that are not what they should be** go to `opms/quarantine/` under the media root.
- **Infrared:** OPMS does not say which camera is infrared. Once NANNAR does, record it with
  `set-line --code tml --right-camera infrared`; it also corrects the files already here.
- **Plain HTTP:** the API has no HTTPS yet. Staging and production refuse to start with it unless
  `OACS_OPMS_ALLOW_HTTP=true` accepts the risk.


## Verification

People decide whether an alarm is real; models only suggest. Tables: `class_lists`,
`alarm_classes` and `class_remaps` (the versioned class list), `suggestions` with
`suggestion_classes` and `detections` (model results), `labels` with their classes, arc segments
and tags, `detection_reviews`, and `audit_records` (the activity log).

| Route | What it does |
| ----- | ------------ |
| `GET /api/v1/alarms/next-unverified` | The oldest unverified alarm matching the queue's filters, or null. |
| `GET /api/v1/alarms/{id}/review` | Status, every label (newest first) and the newest run of each model with its boxes and their reviews. |
| `POST /api/v1/alarms/{id}/review` | Saves a verdict with classes, segments, tags and detection reviews in one transaction. Send `previous_label_id`; 409 `label_changed` if someone labelled it since. |
| `POST /api/v1/alarms/{id}/detections/{id}/review` | Marks one detection correct or incorrect by itself. |
| `POST /api/v1/alarms/{id}/status` | Starts or drops a review, sends a true alarm to follow-up, or closes it (`alarms.close`, with a note). |
| `POST /api/v1/alarms/{id}/suggestions` | Saves a model run. For the ML service, with a connected system's key that has `ml.run`. |
| `GET /api/v1/classes` | The class list in use. |
| `POST /api/v1/model-evaluations` | Saves a model version's held-out test results. For the ML service (`ml.run`). |
| `GET /api/v1/model-performance/held-out` | The saved test results: every version, and one in full (`?id=`). |
| `GET /api/v1/model-performance/live` | Right and wrong detections, from reviewers' verdicts. |
| `POST /api/v1/classes/versions` | Replaces the class list (`classes.manage`). Each old class must be kept, replaced or retired. |

- **Nothing is overwritten.** Triggers refuse to change or delete labels and detection reviews, so
  a labelled alarm cannot be deleted: `seed-alarms --reset` fails once a demo alarm has a label.
- **Status:** a true or false verdict makes an alarm `verified`; `uncertain` leaves it
  `in_review`. A true alarm in follow-up or closed stays there when it is confirmed again.
- **Thresholds:** each class has its own. Results below it are stored, with `counts: false`.
- **The class list** is the ten classes of the classification table (version 2): four spark
  severities, three kinds of equipment and three kinds of arc. Version 1 had the 20 classes of
  `ai/oacs_taxonomy.py`; the ten keep their codes, and its ten causes of false alarms are retired.
  All are for both overhead-line systems, with a threshold of 0.5.
- `audit_records` are protected for 180 days; the job that deletes older ones is not built yet.

## Demo routes (from the old Node demo server)

The web client's demo features (alarm queue events, verification, AI runs, batch staging,
retraining, the holding area, uploads, exports) used to be an Express server in
`demo/app/server/`. They now live here, in `api/demo/` and `services/demo/`, under `/api/v1`
with the same request and response shapes, and behind sign-in like every other route.
`GET /api/v1/media?path=` also accepts a signed link to one file, which Label Studio gets so it can
fetch clips without a session. Those links last `OACS_LABEL_STUDIO_LINK_DAYS` (7 to 14 days by
default), because Label Studio keeps them in its tasks. They replace `OACS_MEDIA_TOKEN`, one
fixed token that opened every file; tasks made with it need sending again.

- **Data stays in files.** `services/demo/store.py` keeps the JSONL files under
  `<OACS_DEMO_REPO_ROOT>/data/curated` in memory, writes them in the same format, and reloads a
  file when it changes on disk. No database tables are involved. Run one API process (one
  uvicorn worker): the store, AI workers and background jobs live in that process.
- **AI workers and jobs** (VLM, OHL, spark, training) are child processes held on `app.state`,
  started on first use and killed at shutdown. Their interpreters and weights are the
  `OACS_ARC_VLM_*`, `OACS_OHL_*`, `OACS_SPARK_*` settings; without them the routes answer
  "unavailable".
- **Scheduled retraining** checks hourly when its schedule is enabled (Admin). It is off in the
  `test` environment; `OACS_DEMO_RETRAIN_SCHEDULER` overrides.
- **ffmpeg** must be on the PATH (the Docker image has it).
- **CLI:** `oacs demo sync-queue | clear-queue | validate-detections`.

Settings are in `.env.example` under the demo section. In Docker, the repo root's
`docker-compose.yml` mounts the repository's `data/`, `models/`, `ai/` and `datasets/` into the
API container (`docker-compose.demo-data.yml`).

### Label Studio in Docker

`docker-compose.label-studio.yml` runs Label Studio with its own PostgreSQL on
http://localhost:8082, apart from the OACS stack. Set the `LABEL_STUDIO_*` values in `.env` (see
`.env.example`), then:

```bash
docker compose -f docker-compose.label-studio.yml up -d --wait
python3 ../ai/scripts/setup_labelstudio_docker_project.py   # once: the MTR_demo project
```

The backend cannot send detections to it yet: `services/demo/label_studio.py` still writes to a
Label Studio installed in `.venv-labelstudio`. It has to use Label Studio's API first.

### Training data and retraining runs

`api/training.py`, `services/training/`, tables `training_picks`, `training_tasks`,
`training_runs` and `training_run_items`. Every route needs `ml.train`.

- **Training Data** decides per verified alarm: training (sent to Label Studio, one task per
  camera), test (never trained on), hold or skip. Training and test are final.
- **Staging Area:** held alarms wait by class until 10 of them have built up (MTR asked for about
  8 to 10), then `POST /training/staging/{class}/release` sends the group together. "Similar"
  is the same class for now.
- **Retraining run:** `POST /training/runs` keeps a fixed copy of every boxed clip of the chosen
  classes. Nothing trains from it yet: the ML team downloads it from Model Training, or from
  `GET /training/runs/{id}/snapshot`:

```json
{
  "run": 3,
  "started_at": "2026-12-23T03:45:00+00:00",
  "classes": ["excessive_spark", "false_alarm"],
  "class_list_version": 2,
  "clips": [
    {
      "alarm": "552502",
      "alarm_id": "982c2e70-…",
      "camera": "left",
      "video": "opms/tml/2026/12/18/552502_left.mp4",
      "verdict": "true_alarm",
      "classes": ["excessive_spark", "section_insulator"],
      "boxes": [{"type": "videorectangle", "value": {"labels": ["Excessive spark"], "sequence": [{"frame": 46, "time": 1.84, "x": 40, "y": 30, "width": 10, "height": 12, "enabled": true}]}}]
    }
  ]
}
```

`classes` holds class codes; `false_alarm` means false alarms with no class, whose clips have no
boxes (nothing to flag). `video` is relative to the media root (`OACS_MEDIA_ROOT`). Boxes are
Label Studio video rectangles: `x`, `y`, `width` and `height` in percent of the frame, on the
keyframes in `sequence`; labels are class names of the class list version given. A clip keeps
all its alarm's boxes, also of classes not chosen: the training script decides what to do with
those.

## Conventions

- **Configuration** comes only from environment variables (`OACS_` prefix); see `.env.example`.
  Secrets never go in code, logs or the repo.
- **Errors** all use one shape: `{"error": {"code", "message", "reference"}}`. Raise
  `AppError` (or `NotFoundError`, `ConflictError`) from services; never return error dicts by hand.
- **Request IDs.** Every response carries `X-Request-ID`, which also appears in every log line
  and as the error `reference`.
- **Database sessions** come from the `DbSession` dependency: one transaction per request,
  committed on success and rolled back on error.
- **Times** are stored in UTC (`timestamptz`).
- **Migrations** are reviewed by hand. Add new structures first and remove old ones in a later
  release.

## Health checks

- `GET /health/live`: the process is running.
- `GET /health/ready`: the database and Redis answer (503 if not).

Workers have no HTTP port; their container health check uses `celery inspect ping`.
