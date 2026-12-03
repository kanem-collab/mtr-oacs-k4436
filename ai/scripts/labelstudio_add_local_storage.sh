#!/usr/bin/env bash
# Register Local Files storage for a project (required for /data/local-files/ URLs).
# Does NOT sync tasks — import JSON separately.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VENV="$ROOT/.venv-labelstudio"
FRAMES="$ROOT/data/curated/frames"
PROJECT="${1:-mtr_section_insulator}"
CATEGORY="${2:-section insulator}"
STORAGE_PATH="$FRAMES/$CATEGORY"

if [[ ! -d "$VENV" ]]; then
  echo "run first: bash scripts/setup_labelstudio.sh"
  exit 1
fi

# shellcheck disable=SC1091
source "$VENV/bin/activate"
export LABEL_STUDIO_BASE_DATA_DIR="$ROOT/data/labelstudio"
export LABEL_STUDIO_LOCAL_FILES_SERVING_ENABLED=true
export LABEL_STUDIO_LOCAL_FILES_DOCUMENT_ROOT="$FRAMES"

LS_PKG="$VENV/lib/python3.11/site-packages/label_studio"
cd "$LS_PKG"

python manage.py shell -c "
from io_storages.localfiles.models import LocalFilesImportStorage
from projects.models import Project

project = Project.objects.get(title='${PROJECT}')
path = '${STORAGE_PATH}'
storage, created = LocalFilesImportStorage.objects.get_or_create(
    project=project,
    path=path,
    defaults={'use_blob_urls': True, 'title': '${CATEGORY} frames'},
)
print('storage', 'created' if created else 'exists', storage.id, storage.path)
"
