# syntax=docker/dockerfile:1
#
# OACS WebMMI: API + built UI in a single container (CPU only).
# Build context is the REPO ROOT because the server also needs ai/scripts/
# (catalog importer, model worker scripts). Use docker-compose.yml at the
# repo root, or:
#   docker build -f demo/app/Dockerfile -t oacs-webmmi .
#
# data/ and models/ are NOT baked into the image; they are mounted at
# /repo/data and /repo/models at runtime (see docker-compose.yml).
#
# The container mirrors the repo layout under /repo so server/config.ts
# resolves REPO_ROOT, data/ and ai/scripts/ exactly as it does on a host.

ARG NODE_VERSION=22

# Retry npm downloads on slow or flaky connections instead of failing the build.
ARG NPM_RETRY="--fetch-retries=5 --fetch-retry-mintimeout=20000 --fetch-retry-maxtimeout=120000"

# ---- 1. Build the React client -------------------------------------------
FROM node:${NODE_VERSION}-bookworm-slim AS client-build
WORKDIR /repo/demo/app/client
ARG NPM_RETRY
COPY demo/app/client/package.json demo/app/client/package-lock.json ./
RUN npm ci ${NPM_RETRY}
COPY demo/app/client/ ./
RUN npm run build

# ---- 2. Install server dependencies --------------------------------------
FROM node:${NODE_VERSION}-bookworm-slim AS server-deps
WORKDIR /repo/demo/app
COPY demo/app/package.json demo/app/package-lock.json ./
# Dev dependencies are kept: the server runs TypeScript directly via tsx.
ARG NPM_RETRY
RUN npm ci ${NPM_RETRY}

# ---- 3. Runtime ------------------------------------------------------------
FROM node:${NODE_VERSION}-bookworm-slim AS app

# ffmpeg/ffprobe: transcode clips the browser cannot play (server/index.ts).
# python3: catalog importer behind Admin -> "Rescan & rebuild catalog".
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg python3 \
 && rm -rf /var/lib/apt/lists/*

ENV NODE_ENV=production \
    PORT=8787

WORKDIR /repo/demo/app
COPY --from=server-deps /repo/demo/app/node_modules ./node_modules
COPY demo/app/package.json demo/app/tsconfig.json ./
COPY demo/app/server ./server
COPY --from=client-build /repo/demo/app/client/dist ./client/dist
COPY ai/scripts /repo/ai/scripts

RUN mkdir -p /repo/data /repo/models \
 && chown -R node:node /repo/data /repo/models
USER node

EXPOSE 8787
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD node -e "fetch('http://127.0.0.1:'+process.env.PORT+'/api/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"

CMD ["./node_modules/.bin/tsx", "server/index.ts"]
