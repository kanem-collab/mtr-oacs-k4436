#!/usr/bin/env bash
# Deprecated — use scripts/start_labelstudio.sh (single instance on :8080).
echo "use: bash scripts/start_labelstudio.sh"
exec bash "$(dirname "$0")/../..art_labelstudio.sh"
