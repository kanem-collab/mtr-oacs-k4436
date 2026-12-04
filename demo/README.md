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
- CPU only: "Run AI spark detection" and "Run OHL" need the GPU / Python model environments, which are not in this image yet.