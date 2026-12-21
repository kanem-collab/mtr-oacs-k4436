# syntax=docker/dockerfile:1
#
# OACS web client: the built React app, served by nginx, which also forwards /api/v1 and
# /health to the backend so page and API share one origin (the session cookie needs that).
# Build context is demo/app. The root docker-compose.yml builds and runs it with the backend:
#
#   docker compose up --build        # from the repo root; open http://localhost:8080

ARG NODE_VERSION=22

# ---- 1. Build the client ---------------------------------------------------
FROM node:${NODE_VERSION}-bookworm-slim AS build
WORKDIR /client
# Retry npm downloads on slow or flaky connections instead of failing the build.
ARG NPM_RETRY="--fetch-retries=5 --fetch-retry-mintimeout=20000 --fetch-retry-maxtimeout=120000"
COPY client/package.json client/package-lock.json ./
RUN npm ci ${NPM_RETRY}
COPY client/ ./
# Empty: the client calls relative /api/v1 URLs on this same origin (see BACKEND_ORIGIN in
# src/api.ts).
ENV VITE_OACS_API_URL=""
RUN npm run build

# ---- 2. Serve it -------------------------------------------------------------
FROM nginx:1.27-alpine
# Where nginx forwards API requests: the backend service in docker-compose.yml.
ENV OACS_API_UPSTREAM=api:8000
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /client/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1/ || exit 1
