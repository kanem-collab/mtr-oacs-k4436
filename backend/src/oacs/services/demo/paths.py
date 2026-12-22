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
    media_signing_key: str
    label_studio_link_days: int
    arc_vlm_python: str
    ohl_detect_python: str
    spark_detect_python: str
    ohl_section_insulator_weights: str
    ohl_neutral_section_weights: str
    spark_dualhead_weights: str

    @classmethod
    def from_settings(cls, settings: Settings) -> "DemoPaths":
        root = _abs(settings.demo_repo_root)
        python = settings.label_studio_python

        def path_or(value: Path | None, *default: str) -> str:
            return _abs(value) if value else os.path.join(root, *default)

        ohl_python = path_or(settings.ohl_detect_python, ".venv-yolo", "bin", "python")
        return cls(
            repo_root=root,
            label_studio_url=settings.label_studio_url,
            label_studio_python=_abs(python)
            if python
            else os.path.join(root, ".venv-labelstudio", "bin", "python"),
            label_studio_default_project_title=settings.label_studio_default_project_title,
            label_studio_project_id=settings.label_studio_project_id,
            label_studio_media_base=settings.label_studio_media_base,
            media_signing_key=settings.media_signing_key.get_secret_value(),
            label_studio_link_days=settings.label_studio_link_days,
            arc_vlm_python=path_or(settings.arc_vlm_python, ".venv-arc-vlm", "bin", "python"),
            ohl_detect_python=ohl_python,
            spark_detect_python=_abs(settings.spark_detect_python)
            if settings.spark_detect_python
            else ohl_python,
            ohl_section_insulator_weights=path_or(
                settings.ohl_section_insulator_weights,
                "models",
                "yolo-section-insulator",
                "best.pt",
            ),
            ohl_neutral_section_weights=path_or(
                settings.ohl_neutral_section_weights,
                "models",
                "yolo-neutral-section-crop",
                "best.pt",
            ),
            spark_dualhead_weights=path_or(
                settings.spark_dualhead_weights,
                "ai",
                "models",
                "spark-dualhead-yolo",
                "v2.1",
                "dualhead.pt",
            ),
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
        return os.path.join(self.retraining_dir, "next-batch.jsonl")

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
    def alarm_queue_staging_dir(self) -> str:
        return os.path.join(self.catalog_dir, "alarm_queue_staging")

    @property
    def retraining_dir(self) -> str:
        return os.path.join(self.curated_dir, "retraining")

    @property
    def retrain_script(self) -> str:
        return self.repo("ai", "scripts", "retrain_spark_demo.py")

    @property
    def demo_uploads_dir(self) -> str:
        return self.repo("data", "raw", "demo_uploads")

    @property
    def importer_script(self) -> str:
        return self.repo("ai", "scripts", "build_event_catalog.py")

    @property
    def serve_roots(self) -> tuple[str, ...]:
        """Folders media may be served from (the path traversal guard)."""
        return (self.data_dir, self.repo("ai", "models", "demos"))

    def resolve(self, rel: str) -> str:
        """``path.resolve(REPO_ROOT, rel)``: lexical, so ``..`` cannot hide behind a symlink."""
        return os.path.normpath(os.path.join(self.repo_root, rel))

    def inside_repo(self, abs_path: str) -> bool:
        return abs_path.startswith(self.repo_root + os.sep)
