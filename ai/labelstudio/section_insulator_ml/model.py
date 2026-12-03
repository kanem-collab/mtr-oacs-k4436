"""Minimal Label Studio ML backend for section-insulator YOLO pre-labeling."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import unquote, urlparse, parse_qs

from label_studio_ml.model import LabelStudioMLBase
from label_studio_ml.response import ModelResponse
from ultralytics import YOLO

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_WEIGHTS = REPO_ROOT / "models" / "yolo-section-insulator" / "best.pt"
CLASS_NAME = "section insulator"
FRAMES_ROOT = REPO_ROOT / "data" / "curated" / "frames"


def resolve_image_path(task: Dict, getter) -> str:
    url = task["data"]["image"]
    try:
        return getter(url, task_id=task.get("id"))
    except Exception:
        pass

    if url.startswith("/data/local-files/"):
        rel = unquote(parse_qs(urlparse(url).query).get("d", [""])[0])
        local = FRAMES_ROOT / rel
        if local.is_file():
            return str(local.resolve())

    raise FileNotFoundError(f"cannot resolve image path for task: {url}")


class SectionInsulatorYOLO(LabelStudioMLBase):
    def setup(self) -> None:
        weights = Path(os.getenv("YOLO_WEIGHTS", str(DEFAULT_WEIGHTS)))
        if not weights.is_file():
            raise FileNotFoundError(f"YOLO weights not found: {weights}")
        self.score_threshold = float(os.getenv("MODEL_SCORE_THRESHOLD", "0.25"))
        self.model = YOLO(str(weights))
        self.set("model_version", weights.name)
        logger.info("loaded YOLO model: %s (threshold=%.2f)", weights, self.score_threshold)

    def predict(
        self,
        tasks: List[Dict],
        context: Optional[Dict] = None,
        **kwargs,
    ) -> ModelResponse:
        from_name, to_name, _, _ = self._rectangle_tag()
        predictions = []

        for task in tasks:
            image_path = resolve_image_path(task, self.get_local_path)
            results = self.model.predict(
                image_path,
                conf=self.score_threshold,
                verbose=False,
            )
            regions = []
            boxes = results[0].boxes
            if boxes is not None:
                for i in range(len(boxes)):
                    score = float(boxes.conf[i])
                    x, y, w, h = boxes.xywhn[i].tolist()
                    regions.append(
                        {
                            "from_name": from_name,
                            "to_name": to_name,
                            "type": "rectanglelabels",
                            "value": {
                                "rectanglelabels": [CLASS_NAME],
                                "x": (x - w / 2) * 100,
                                "y": (y - h / 2) * 100,
                                "width": w * 100,
                                "height": h * 100,
                            },
                            "score": score,
                        }
                    )

            avg_score = sum(r["score"] for r in regions) / max(len(regions), 1)
            predictions.append(
                {
                    "result": regions,
                    "score": avg_score,
                    "model_version": self.get("model_version"),
                }
            )

        return ModelResponse(predictions=predictions)

    def _rectangle_tag(self) -> tuple[str, str, str, list]:
        for from_name, info in self.parsed_label_config.items():
            if info["type"] == "RectangleLabels":
                to_name = info["to_name"][0]
                value = info["inputs"][0]["value"]
                labels = info.get("labels") or [CLASS_NAME]
                return from_name, to_name, value, labels
        raise ValueError("Label config must include one RectangleLabels tag bound to Image")
