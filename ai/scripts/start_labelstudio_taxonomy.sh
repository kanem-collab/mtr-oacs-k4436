#!/usr/bin/env bash
# Deprecated: taxonomy lives on the same instance as bbox (port 8081).
exec "$(cd "$(dirname "$0")" && pwd)/start_labelstudio.sh" "$@"