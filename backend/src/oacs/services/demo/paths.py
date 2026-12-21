"""Where the demo files live, worked out once from the settings (the Node server's config.ts)."""

import os
from dataclasses import dataclass
from pathlib import Path

from oacs.settings import Settings


def _abs(path: Path | str) -> str:
    # Like Node's path.resolve: absolute and normalised, symlinks left alone.
    return os.path.abspath(path)


@dataclass(frozen=True)
class DemoPaths:
    """Absolute paths, as strings so the path checks match the Node server's exactly."""

    repo_root: str
    label_studio_url: str
    label_studio_python: str
    label_studio_default_project_title: str
    label_studio_project_id: str
    label_studio_media_base: str
    media_token: str

    @classmethod
    def from_settings(cls, settings: Settings) -> "DemoPaths":
        root = _abs(settings.demo_repo_root)
        python = settings.label_studio_python
        return cls(
            repo_root=root,
            label_studio_url=settings.label_studio_url,
            label_studio_python=_abs(python)
            if python
            else os.path.join(root, ".venv-labelstudio", "bin", "python"),
            label_studio_default_project_title=settings.label_studio_default_project_title,
            label_studio_project_id=settings.label_studio_project_id,
            label_studio_media_base=settings.label_studio_media_base,
            media_token=settings.media_token.get_secret_value(),
        )

    def repo(self, *parts: str) -> str:
        return os.path.join(self.repo_root, *parts)

    @property
    def data_dir(self) -> str:
        return self.repo("data")

    @property
    def curated_dir(self) -> str:
        return self.repo("data", "curated")

    @property
    def catalog_dir(self) -> str:
        return os.path.join(self.curated_dir, "catalog")

    @property
    def labels_dir(self) -> str:
        return os.path.join(self.curated_dir, "labels")

    @property
    def exports_dir(self) -> str:
        return os.path.join(self.curated_dir, "exports")

    @property
    def events_jsonl(self) -> str:
        return os.path.join(self.catalog_dir, "events.jsonl")

    @property
    def media_issues_csv(self) -> str:
        return os.path.join(self.catalog_dir, "media_issues.csv")

    def label_file(self, name: str) -> str:
        return os.path.join(self.labels_dir, name)

    @property
    def retrain_batch_jsonl(self) -> str:
        return os.path.join(self.curated_dir, "retraining", "next-batch.jsonl")

    @property
    def model_performance_dir(self) -> str:
        return self.repo("datasets", "model_performance")

    @property
    def label_studio_db(self) -> str:
        return self.repo("data", "labelstudio", "label_studio.sqlite3")

    @property
    def label_studio_import_script(self) -> str:
        return self.repo("ai", "scripts", "labelstudio_import_task.py")

    @property
    def serve_roots(self) -> tuple[str, ...]:
        """Folders media may be served from (the path traversal guard)."""
        return (self.data_dir, self.repo("ai", "models", "demos"))

    def resolve(self, rel: str) -> str:
        """``path.resolve(REPO_ROOT, rel)``: lexical, so ``..`` cannot hide behind a symlink."""
        return os.path.normpath(os.path.join(self.repo_root, rel))

    def inside_repo(self, abs_path: str) -> bool:
        return abs_path.startswith(self.repo_root + os.sep)
