"""Left/right camera detection and spurious-edge cropping for OPMS clips."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from PIL import Image
from torchvision import models, transforms

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SIDE_MODEL = REPO_ROOT / "models" / "vivit-side-v1"
SIDES = ("left", "right")
SIDE2ID = {s: i for i, s in enumerate(SIDES)}
ID2SIDE = {i: s for s, i in SIDE2ID.items()}

EVAL_TRANSFORM = transforms.Compose(
    [
        transforms.Resize(256),
        transforms.CenterCrop(224),
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
    ]
)

EVAL_TRANSFORM_ARRAY = transforms.Compose(
    [
        transforms.ToPILImage(),
        transforms.Resize(256),
        transforms.CenterCrop(224),
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
    ]
)


def companion_jpg_for_video(video_path: Path | str) -> Path | None:
    """Return the OPMS still JPG next to a clip mp4, e.g. 488818_left.mp4 -> 488818_left.jpg."""
    video_path = Path(video_path)
    jpg = video_path.with_suffix(".jpg")
    return jpg if jpg.exists() else None


def side_from_filename(path: Path | str) -> str | None:
    stem = Path(path).stem.lower()
    if stem.endswith("_left"):
        return "left"
    if stem.endswith("_right"):
        return "right"
    return None


def crop_frame_for_side(frame: np.ndarray, side: str) -> np.ndarray:
    """Drop the outer 50%% edge where overlays / sky clutter usually sit."""
    if side not in SIDE2ID:
        return frame
    h, w = frame.shape[:2]
    if w < 4:
        return frame
    half = w // 2
    if side == "left":
        return frame[:, half:, :].copy()
    return frame[:, :half, :].copy()


def crop_frames_for_side(frames: list[np.ndarray], side: str) -> list[np.ndarray]:
    return [crop_frame_for_side(f, side) for f in frames]


class SideClassifier(nn.Module):
    def __init__(self, num_classes: int = 2) -> None:
        super().__init__()
        weights = models.MobileNet_V3_Small_Weights.IMAGENET1K_V1
        self.backbone = models.mobilenet_v3_small(weights=weights)
        in_features = self.backbone.classifier[-1].in_features
        self.backbone.classifier[-1] = nn.Linear(in_features, num_classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.backbone(x)


def load_side_model(model_dir: Path | None = None, device: torch.device | None = None):
    model_dir = Path(model_dir or DEFAULT_SIDE_MODEL)
    meta_path = model_dir / "side_meta.json"
    weights_path = model_dir / "side_classifier.pt"
    if not weights_path.exists():
        raise FileNotFoundError(f"side model not found: {weights_path} (run train_side_classifier.py)")

    device = device or torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = SideClassifier(num_classes=len(SIDES)).to(device)
    model.load_state_dict(torch.load(weights_path, map_location=device))
    model.eval()

    meta = {}
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    return model, meta, device


@torch.no_grad()
def predict_side_from_frame(
    frame: np.ndarray,
    model: nn.Module,
    device: torch.device,
) -> tuple[str, float]:
    tensor = EVAL_TRANSFORM_ARRAY(frame).unsqueeze(0).to(device)
    logits = model(tensor)
    probs = torch.softmax(logits, dim=-1)[0]
    pred_id = int(probs.argmax().item())
    return ID2SIDE[pred_id], float(probs[pred_id].item())


@torch.no_grad()
def predict_side_from_jpg(
    jpg_path: Path | str,
    model: nn.Module,
    device: torch.device,
) -> tuple[str, float]:
    img = Image.open(jpg_path).convert("RGB")
    tensor = EVAL_TRANSFORM(img).unsqueeze(0).to(device)
    logits = model(tensor)
    probs = torch.softmax(logits, dim=-1)[0]
    pred_id = int(probs.argmax().item())
    return ID2SIDE[pred_id], float(probs[pred_id].item())


def resolve_side(
    video_path: Path,
    frames: list[np.ndarray] | None,
    *,
    model: nn.Module | None = None,
    device: torch.device | None = None,
    prefer_model: bool = True,
) -> tuple[str, str]:
    """Return (side, source) where source is 'model', 'filename', or 'default'."""
    filename_side = side_from_filename(video_path)
    if prefer_model and model is not None:
        device = device or next(model.parameters()).device
        jpg = companion_jpg_for_video(video_path)
        if jpg is not None:
            pred, conf = predict_side_from_jpg(jpg, model, device)
            if conf >= 0.6:
                return pred, "model"
        if frames:
            mid = frames[len(frames) // 2]
            pred, conf = predict_side_from_frame(mid, model, device)
            if conf >= 0.6:
                return pred, "model"
    if filename_side:
        return filename_side, "filename"
    return "right", "default"


def frames_with_auto_crop(
    video_path: Path,
    *,
    num_frames: int,
    trim_start_s: float,
    trim_end_s: float,
    side_model: nn.Module | None = None,
    side_device: torch.device | None = None,
) -> tuple[list[np.ndarray], str, str]:
    from vivit_video import read_video_frames

    raw = read_video_frames(
        video_path,
        num_frames=num_frames,
        trim_start_s=trim_start_s,
        trim_end_s=trim_end_s,
    )
    side, source = resolve_side(
        video_path,
        raw,
        model=side_model,
        device=side_device,
    )
    return crop_frames_for_side(raw, side), side, source
