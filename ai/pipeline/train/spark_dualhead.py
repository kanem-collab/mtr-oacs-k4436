"""Spark dual-head detector — one backbone, two prediction heads.

Training recipe **v2.1** (replaces v2.0 stretch-resize + no-aug + early stop)
===============================================================================
v2.0 stopped early (~epoch 20) with distorted boxes (mean IoU ~0.17). v2.1 uses:

- **Letterbox** to 640×640 (aspect preserved, gray 114 padding) — no stretch.
- **Augmentation** on the train split only (flip, scale/translate, HSV).
- **120 full epochs** — no early stopping; cosine LR after 3-epoch warmup.
- Checkpoints: ``dualhead.pt`` (best val detection loss), ``dualhead_last.pt`` (final epoch).

Mosaic 2×2 is **deliberately omitted** in v2.1 to keep the trainer easy to read;
it can be added later without changing the dual-head architecture.

Architecture (one forward pass per image)
=========================================

    Image  ──►  letterbox ──►  YOLO11n backbone + neck (layers 0–22)
                      │
          ┌───────────┴───────────┐
          ▼                       ▼
   STAGE 1 — Detect (nc=1)   STAGE 2 — tier MLP on P3 RoIAlign
          │                       │
   spark_conf per box        tier + tier_conf per box

Inference ``box_xyxy`` is always in **original image pixel coordinates** (letterbox undone).

Example::

    python -m ai.pipeline train spark-dualhead --device 0
    python -m ai.pipeline train spark-dualhead --smoke --device 0
    python -m ai.pipeline train spark-dualhead --self-test
"""

from __future__ import annotations

import argparse
import math
import random
import sys
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset

from ai.pipeline.paths import REPO_ROOT, SPARK_DUALHEAD_WEIGHTS, SPARK_TIERS_DATA

# ---------------------------------------------------------------------------
# Training hyperparameters (change here for experiments)
# ---------------------------------------------------------------------------
EPOCHS = 120  # always train the full schedule (no early stop)
BATCH_SIZE = 8  # images per optimizer step
IMG_SIZE = 640  # letterbox target square side
LR = 1e-3  # AdamW peak learning rate (after warmup)
SEED = 42  # reproducible shuffle / init
WARMUP_EPOCHS = 3  # linear ramp 0 → LR
LR_MIN_RATIO = 0.01  # cosine floor = LR * this value

LETTERBOX_FILL = (114, 114, 114)  # BGR padding (YOLO default gray)
MIN_BOX_PX = 2.0  # drop boxes smaller than this after augment

# Neck feature indices in the pretrained YOLO11n ModuleList (P3, P4, P5).
NECK_P3_IDX = 16
NECK_P4_IDX = 19
NECK_P5_IDX = 22
FEAT_INDICES = (NECK_P3_IDX, NECK_P4_IDX, NECK_P5_IDX)

ROI_POOL_SIZE = 4
P3_STRIDE = 8.0

TIER_NAMES = ("Normal spark", "Spark", "Excessive spark")
SPARK_CLASS_NAME = "Spark"
WEIGHTS_FILE = "dualhead.pt"
WEIGHTS_FILE_LAST = "dualhead_last.pt"
PRETRAINED_BACKBONE = REPO_ROOT / "yolo11n.pt"

NMS_CONF = 0.25
NMS_IOU = 0.45


def log(msg: str) -> None:
    """Print a line to stdout (matches other pipeline modules)."""
    print(msg, flush=True)


@dataclass(frozen=True)
class LetterboxInfo:
    """Scale + pad used to fit an original image into IMG_SIZE×IMG_SIZE."""

    orig_h: int
    orig_w: int
    scale: float
    pad_x: float  # left padding in letterboxed pixels
    pad_y: float  # top padding in letterboxed pixels

    @classmethod
    def from_shape(cls, h: int, w: int, img_size: int = IMG_SIZE) -> LetterboxInfo:
        """Compute letterbox parameters (same idea as Ultralytics ``letterbox``)."""
        scale = min(img_size / h, img_size / w)
        new_w = round(w * scale)
        new_h = round(h * scale)
        pad_x = (img_size - new_w) / 2.0
        pad_y = (img_size - new_h) / 2.0
        return cls(orig_h=h, orig_w=w, scale=scale, pad_x=pad_x, pad_y=pad_y)


def letterbox_bgr_image(bgr: np.ndarray, img_size: int = IMG_SIZE) -> tuple[np.ndarray, LetterboxInfo]:
    """Resize-with-aspect-ratio, pad with gray; return image and transform metadata."""
    h, w = bgr.shape[:2]
    info = LetterboxInfo.from_shape(h, w, img_size)
    new_w = round(w * info.scale)
    new_h = round(h * info.scale)
    if (new_w, new_h) != (w, h):
        bgr = cv2.resize(bgr, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
    top = int(round(info.pad_y - 0.1))
    bottom = int(round(info.pad_y + 0.1))
    left = int(round(info.pad_x - 0.1))
    right = int(round(info.pad_x + 0.1))
    bgr = cv2.copyMakeBorder(bgr, top, bottom, left, right, cv2.BORDER_CONSTANT, value=LETTERBOX_FILL)
    return bgr, info


def letterbox_boxes_xywhn(
    boxes_xywhn: list[list[float]], info: LetterboxInfo, img_size: int = IMG_SIZE
) -> list[list[float]]:
    """Map normalized xywh on the **original** image to normalized xywh on the letterboxed square.

    Math (center x on original in pixels: cx = x * orig_w)::
        cx' = cx * scale + pad_x
        normalize: x' = cx' / img_size,  w' = (w * orig_w) * scale / img_size
    """
    out: list[list[float]] = []
    for x, y, bw, bh in boxes_xywhn:
        cx = x * info.orig_w * info.scale + info.pad_x
        cy = y * info.orig_h * info.scale + info.pad_y
        w_px = bw * info.orig_w * info.scale
        h_px = bh * info.orig_h * info.scale
        out.append([cx / img_size, cy / img_size, w_px / img_size, h_px / img_size])
    return out


def inverse_letterbox_xyxy(xyxy_lb: np.ndarray, info: LetterboxInfo) -> np.ndarray:
    """Map xyxy in letterbox **pixel** coords back to original-image pixel coords."""
    x1, y1, x2, y2 = xyxy_lb
    return np.array(
        [
            (x1 - info.pad_x) / info.scale,
            (y1 - info.pad_y) / info.scale,
            (x2 - info.pad_x) / info.scale,
            (y2 - info.pad_y) / info.scale,
        ],
        dtype=np.float64,
    )


def clip_xyxy(xyxy: np.ndarray, width: float, height: float) -> np.ndarray:
    """Clamp a pixel xyxy box to lie inside [0, width] × [0, height]."""
    x1, y1, x2, y2 = xyxy
    return np.array(
        [
            max(0.0, min(width, x1)),
            max(0.0, min(height, y1)),
            max(0.0, min(width, x2)),
            max(0.0, min(height, y2)),
        ],
        dtype=np.float64,
    )


def xywhn_to_xyxy_pixels(boxes_xywh: torch.Tensor, img_w: float, img_h: float) -> torch.Tensor:
    """Convert normalized xywh (0–1) to xyxy pixel coords on a given canvas size."""
    x, y, w, h = boxes_xywh.unbind(-1)
    x1 = (x - w / 2) * img_w
    y1 = (y - h / 2) * img_h
    x2 = (x + w / 2) * img_w
    y2 = (y + h / 2) * img_h
    return torch.stack((x1, y1, x2, y2), dim=-1)


def xyxy_pixels_to_xywhn(x1: float, y1: float, x2: float, y2: float, w: float, h: float) -> list[float]:
    """Convert pixel xyxy on a w×h canvas to normalized xywh."""
    cx = (x1 + x2) / 2.0 / w
    cy = (y1 + y2) / 2.0 / h
    bw = (x2 - x1) / w
    bh = (y2 - y1) / h
    return [cx, cy, bw, bh]


def augment_horizontal_flip(
    bgr: np.ndarray, boxes_xywhn: list[list[float]], tiers: list[int]
) -> tuple[np.ndarray, list[list[float]], list[int]]:
    """Mirror the image left-right and flip normalized box x centers."""
    flipped = cv2.flip(bgr, 1)
    new_boxes = [[1.0 - x, y, bw, bh] for x, y, bw, bh in boxes_xywhn]
    return flipped, new_boxes, list(tiers)


def augment_scale_translate(
    bgr: np.ndarray, boxes_xywhn: list[list[float]], tiers: list[int]
) -> tuple[np.ndarray, list[list[float]], list[int]]:
    """Apply random scale (0.5–1.5) and translation (≤10% of width/height); drop tiny boxes."""
    h, w = bgr.shape[:2]
    scale = random.uniform(0.5, 1.5)
    dx = random.uniform(-0.1, 0.1) * w
    dy = random.uniform(-0.1, 0.1) * h
    matrix = np.array([[scale, 0.0, dx], [0.0, scale, dy]], dtype=np.float32)
    warped = cv2.warpAffine(bgr, matrix, (w, h), borderValue=LETTERBOX_FILL)

    new_boxes: list[list[float]] = []
    new_tiers: list[int] = []
    for (xn, yn, wn, hn), tier in zip(boxes_xywhn, tiers):
        xyxy = xywhn_to_xyxy_pixels(torch.tensor([[xn, yn, wn, hn]]), w, h)[0].numpy()
        corners = np.array(
            [[xyxy[0], xyxy[1]], [xyxy[2], xyxy[1]], [xyxy[2], xyxy[3]], [xyxy[0], xyxy[3]]],
            dtype=np.float32,
        ).reshape(1, 4, 2)
        corners = cv2.transform(corners, matrix).reshape(4, 2)
        nx1, ny1 = corners.min(axis=0)
        nx2, ny2 = corners.max(axis=0)
        nx1, ny1 = max(0.0, nx1), max(0.0, ny1)
        nx2, ny2 = min(float(w), nx2), min(float(h), ny2)
        if nx2 - nx1 < MIN_BOX_PX or ny2 - ny1 < MIN_BOX_PX:
            continue
        new_boxes.append(xyxy_pixels_to_xywhn(nx1, ny1, nx2, ny2, w, h))
        new_tiers.append(tier)
    return warped, new_boxes, new_tiers


def augment_hsv_jitter(bgr: np.ndarray) -> np.ndarray:
    """Moderate HSV jitter — sparks are bright; brightness shift matters most."""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
    h_ch, s_ch, v_ch = cv2.split(hsv)
    h_ch = (h_ch + random.uniform(-8.0, 8.0)) % 180.0
    s_ch = np.clip(s_ch * random.uniform(0.9, 1.1), 0, 255)
    v_ch = np.clip(v_ch * random.uniform(0.75, 1.25), 0, 255)  # brightness ±25%
    v_ch = np.clip((v_ch - 128.0) * random.uniform(0.8, 1.2) + 128.0, 0, 255)  # contrast ±20%
    merged = cv2.merge([h_ch, s_ch, v_ch]).astype(np.uint8)
    return cv2.cvtColor(merged, cv2.COLOR_HSV2BGR)


def apply_train_augmentations(
    bgr: np.ndarray, boxes_xywhn: list[list[float]], tiers: list[int]
) -> tuple[np.ndarray, list[list[float]], list[int]]:
    """Train-only pipeline: augment in original pixel space, then caller letterboxes.

    Mosaic 2×2 is intentionally not implemented here (v2.1 simplicity); see module docstring.
    """
    image, boxes, labels = bgr, [list(b) for b in boxes_xywhn], list(tiers)
    if random.random() < 0.5:
        image, boxes, labels = augment_horizontal_flip(image, boxes, labels)
    image, boxes, labels = augment_scale_translate(image, boxes, labels)
    image = augment_hsv_jitter(image)
    return image, boxes, labels


def learning_rate_for_epoch(epoch: int, total_epochs: int, base_lr: float = LR) -> float:
    """Linear warmup for the first ``WARMUP_EPOCHS``, then cosine decay to ``LR_MIN_RATIO * base_lr``."""
    if epoch <= WARMUP_EPOCHS:
        return base_lr * (epoch / max(WARMUP_EPOCHS, 1))
    t = (epoch - WARMUP_EPOCHS) / max(total_epochs - WARMUP_EPOCHS, 1)
    t = min(max(t, 0.0), 1.0)
    lr_min = base_lr * LR_MIN_RATIO
    return lr_min + 0.5 * (base_lr - lr_min) * (1.0 + math.cos(math.pi * t))


def letterbox_self_test() -> None:
    """Assert a GT box survives letterbox → inverse within one pixel on a 1920×1080 frame."""
    w0, h0 = 1920, 1080
    box = [0.45, 0.55, 0.12, 0.09]
    info = LetterboxInfo.from_shape(h0, w0, IMG_SIZE)
    lb_box = letterbox_boxes_xywhn([box], info)[0]
    xyxy_lb = xywhn_to_xyxy_pixels(torch.tensor([lb_box]), IMG_SIZE, IMG_SIZE)[0].numpy()
    recovered = inverse_letterbox_xyxy(xyxy_lb, info)
    expected = xywhn_to_xyxy_pixels(torch.tensor([box]), w0, h0)[0].numpy()
    if not np.allclose(recovered, expected, atol=1.0):
        raise AssertionError(f"letterbox round-trip failed: {recovered} vs {expected}")
    log("letterbox self-test: OK")


class _DetectLossShell(nn.Module):
    """Thin wrapper so ultralytics ``v8DetectionLoss`` can read ``model[-1]`` and ``args``."""

    def __init__(self, detect_head: nn.Module, args) -> None:
        super().__init__()
        self.model = nn.ModuleList([detect_head])
        self.args = args


class TierHead(nn.Module):
    """Small MLP on RoI-pooled P3 features → 3 tier logits."""

    def __init__(self, in_channels: int, num_tiers: int = 3, pool_size: int = ROI_POOL_SIZE) -> None:
        super().__init__()
        flat = in_channels * pool_size * pool_size
        self.pool_size = pool_size
        self.net = nn.Sequential(
            nn.Linear(flat, 128),
            nn.ReLU(inplace=True),
            nn.Linear(128, num_tiers),
        )

    def forward(self, pooled: torch.Tensor) -> torch.Tensor:
        """``pooled`` shape (N, C, pool_h, pool_w) → logits (N, num_tiers)."""
        return self.net(pooled.flatten(1))


class SparkDualHead(nn.Module):
    """YOLO11n neck + 1-class Detect head + tier head."""

    def __init__(self, backbone_weights: Path = PRETRAINED_BACKBONE) -> None:
        """Load pretrained YOLO11n layers 0–22 and attach new detect + tier heads."""
        super().__init__()
        from ultralytics import YOLO
        from ultralytics.nn.modules import Detect

        if not backbone_weights.is_file():
            raise FileNotFoundError(f"missing backbone weights: {backbone_weights}")

        pretrained = YOLO(str(backbone_weights)).model
        self.backbone = nn.ModuleList(list(pretrained.model[:23]))
        self.detect_head = Detect(nc=1, ch=(64, 128, 256))
        self.tier_head = TierHead(in_channels=64, num_tiers=len(TIER_NAMES))
        self.stride = torch.zeros(3)

    def forward_neck(self, images: torch.Tensor) -> tuple[list[torch.Tensor], list]:
        """Run layers 0–22; return P3/P4/P5 features and the per-layer cache ``y``."""
        x = images
        y: list = []
        for layer in self.backbone:
            if layer.f != -1:
                if isinstance(layer.f, int):
                    x = y[layer.f]
                else:
                    x = [x if j == -1 else y[j] for j in layer.f]
            x = layer(x)
            y.append(x)
        feats = [y[i] for i in FEAT_INDICES]
        return feats, y

    def forward(self, images: torch.Tensor) -> tuple[dict, torch.Tensor | None]:
        """Training forward: Detect preds dict (tier head is driven from GT RoIs in the loop)."""
        feats, _ = self.forward_neck(images)
        det_out = self.detect_head(feats)
        return det_out, None

    def init_detect_strides(self, device: torch.device) -> None:
        """Set ``detect_head.stride`` like ultralytics does after building a DetectionModel."""
        self.detect_head.training = True
        with torch.no_grad():
            dummy = torch.zeros(1, 3, 256, 256, device=device)
            feats, _ = self.forward_neck(dummy)
            s = 256.0
            self.detect_head.stride = torch.tensor([s / f.shape[-2] for f in feats], device=device)
            self.stride = self.detect_head.stride.clone()
        self.detect_head.bias_init()


def build_detection_loss(model: SparkDualHead, device: torch.device):
    """Build ultralytics v8 detection criterion for stage 1."""
    from ultralytics.utils import DEFAULT_CFG_DICT, IterableSimpleNamespace
    from ultralytics.utils.loss import v8DetectionLoss

    args = IterableSimpleNamespace(**DEFAULT_CFG_DICT)
    shell = _DetectLossShell(model.detect_head, args).to(device)
    return v8DetectionLoss(shell)


def build_rois(batch_idx: torch.Tensor, boxes_xywh: torch.Tensor, img_size: int) -> torch.Tensor:
    """Pack RoIs as (N, 5) tensor: [image_index, x1, y1, x2, y2] in letterboxed pixel coords."""
    if boxes_xywh.numel() == 0:
        return boxes_xywh.new_zeros((0, 5))
    xyxy = xywhn_to_xyxy_pixels(boxes_xywh, float(img_size), float(img_size))
    return torch.cat((batch_idx.view(-1, 1).to(xyxy.dtype), xyxy), dim=1)


def tier_logits_from_boxes(model: SparkDualHead, p3: torch.Tensor, rois: torch.Tensor) -> torch.Tensor:
    """RoIAlign on P3 then tier MLP. Returns empty tensor if no RoIs."""
    if rois.shape[0] == 0:
        return rois.new_zeros((0, len(TIER_NAMES)))
    from torchvision.ops import roi_align

    pooled = roi_align(
        p3,
        rois,
        spatial_scale=1.0 / P3_STRIDE,
        output_size=(ROI_POOL_SIZE, ROI_POOL_SIZE),
        aligned=True,
    )
    return model.tier_head(pooled)


class SparkTiersDataset(Dataset):
    """YOLO-format boxes with tier class ids; optional train-time augmentation before letterbox."""

    def __init__(
        self,
        root: Path,
        split: str,
        img_size: int,
        max_items: int | None = None,
        augment: bool = False,
    ) -> None:
        self.img_size = img_size
        self.augment = augment
        self.samples: list[tuple[Path, Path]] = []
        img_dir = root / "images" / split
        lbl_dir = root / "labels" / split
        for img_path in sorted(img_dir.glob("*.jpg")):
            lbl_path = lbl_dir / f"{img_path.stem}.txt"
            if lbl_path.is_file():
                self.samples.append((img_path, lbl_path))
        if max_items is not None:
            self.samples = self.samples[:max_items]

    def __len__(self) -> int:
        """Number of image/label pairs in this split."""
        return len(self.samples)

    def __getitem__(self, index: int):
        """Load original image → (optional aug) → letterbox → CHW tensor + boxes on letterbox canvas."""
        img_path, lbl_path = self.samples[index]
        bgr = cv2.imread(str(img_path))
        if bgr is None:
            raise FileNotFoundError(img_path)

        boxes: list[list[float]] = []
        tiers: list[int] = []
        text = lbl_path.read_text(encoding="utf-8").strip()
        if text:
            for line in text.splitlines():
                parts = line.split()
                tiers.append(int(float(parts[0])))
                boxes.append(list(map(float, parts[1:5])))

        if self.augment:
            bgr, boxes, tiers = apply_train_augmentations(bgr, boxes, tiers)

        bgr_lb, info = letterbox_bgr_image(bgr, self.img_size)
        boxes = letterbox_boxes_xywhn(boxes, info, self.img_size)

        rgb = bgr_lb[:, :, ::-1].astype(np.float32) / 255.0
        chw = np.transpose(rgb, (2, 0, 1))
        return chw, boxes, tiers, str(img_path)


def collate_spark_batch(batch):
    """Stack images; flatten boxes with batch indices."""
    imgs = torch.from_numpy(np.stack([b[0] for b in batch])).float()
    batch_idx_list: list[int] = []
    bboxes_list: list[list[float]] = []
    tier_list: list[int] = []
    paths = [b[3] for b in batch]
    for img_i, (_, boxes, tiers, _) in enumerate(batch):
        for box, tier in zip(boxes, tiers):
            batch_idx_list.append(img_i)
            bboxes_list.append(box)
            tier_list.append(tier)

    if bboxes_list:
        bboxes = torch.tensor(bboxes_list, dtype=torch.float32)
        tier_cls = torch.tensor(tier_list, dtype=torch.long)
        batch_idx = torch.tensor(batch_idx_list, dtype=torch.long)
    else:
        bboxes = torch.zeros((0, 4), dtype=torch.float32)
        tier_cls = torch.zeros((0,), dtype=torch.long)
        batch_idx = torch.zeros((0,), dtype=torch.long)

    cls_det = torch.zeros_like(tier_cls, dtype=torch.float32)
    return {
        "img": imgs,
        "batch_idx": batch_idx,
        "cls": cls_det,
        "bboxes": bboxes,
        "tier_cls": tier_cls,
        "paths": paths,
    }


def parse_det_preds(det_out) -> dict:
    """Detect head returns a plain dict in training mode."""
    if isinstance(det_out, dict) and "boxes" in det_out:
        return det_out
    raise TypeError(f"unexpected Detect output type: {type(det_out)}")


def run_epoch_train(
    model: SparkDualHead,
    loader: DataLoader,
    det_crit,
    tier_crit: nn.Module,
    optimizer: torch.optim.Optimizer,
    device: torch.device,
) -> tuple[float, float]:
    """One training epoch; returns mean det loss and mean tier loss per batch."""
    model.train()
    model.detect_head.train()
    det_sum = 0.0
    tier_sum = 0.0
    n_batches = 0
    for batch in loader:
        imgs = batch["img"].to(device)
        optimizer.zero_grad(set_to_none=True)

        feats, _ = model.forward_neck(imgs)
        det_preds = parse_det_preds(model.detect_head(feats))
        det_batch = {
            "img": imgs,
            "batch_idx": batch["batch_idx"].to(device),
            "cls": batch["cls"].to(device),
            "bboxes": batch["bboxes"].to(device),
        }
        loss_det, _ = det_crit(det_preds, det_batch)
        loss_det_scalar = loss_det.sum()

        rois = build_rois(det_batch["batch_idx"], det_batch["bboxes"], IMG_SIZE)
        tier_logits = tier_logits_from_boxes(model, feats[0], rois.to(device))
        if tier_logits.shape[0]:
            loss_tier = tier_crit(tier_logits, batch["tier_cls"].to(device))
        else:
            loss_tier = torch.zeros((), device=device)

        (loss_det_scalar + loss_tier).backward()
        optimizer.step()

        det_sum += loss_det_scalar.item()
        tier_sum += loss_tier.item()
        n_batches += 1
    return det_sum / max(n_batches, 1), tier_sum / max(n_batches, 1)


@torch.no_grad()
def run_epoch_val(
    model: SparkDualHead,
    loader: DataLoader,
    det_crit,
    tier_crit: nn.Module,
    device: torch.device,
) -> tuple[float, float]:
    """Validation: det loss on val split + tier top-1 accuracy on GT RoIs."""
    model.train()
    det_sum = 0.0
    tier_correct = 0
    tier_total = 0
    n_batches = 0
    for batch in loader:
        imgs = batch["img"].to(device)
        feats, _ = model.forward_neck(imgs)
        det_preds = parse_det_preds(model.detect_head(feats))
        det_batch = {
            "img": imgs,
            "batch_idx": batch["batch_idx"].to(device),
            "cls": batch["cls"].to(device),
            "bboxes": batch["bboxes"].to(device),
        }
        loss_det, _ = det_crit(det_preds, det_batch)
        det_sum += loss_det.sum().item()
        n_batches += 1

        rois = build_rois(det_batch["batch_idx"], det_batch["bboxes"], IMG_SIZE)
        logits = tier_logits_from_boxes(model, feats[0], rois.to(device))
        if logits.shape[0]:
            labels = batch["tier_cls"].to(device)
            tier_correct += (logits.argmax(dim=1) == labels).sum().item()
            tier_total += labels.numel()

    det_mean = det_sum / max(n_batches, 1)
    acc = tier_correct / max(tier_total, 1)
    return det_mean, acc


def save_checkpoint(model: SparkDualHead, path: Path) -> None:
    """Write weights + human-readable metadata."""
    path.parent.mkdir(parents=True, exist_ok=True)
    meta = {
        "recipe": "v2.1",
        "spark_class": SPARK_CLASS_NAME,
        "tier_names": list(TIER_NAMES),
        "img_size": IMG_SIZE,
        "letterbox": True,
        "neck_indices": list(FEAT_INDICES),
        "roi": {"feature": "P3", "stride": P3_STRIDE, "pool_size": ROI_POOL_SIZE},
    }
    torch.save({"state_dict": model.state_dict(), "meta": meta}, path)
    log(f"saved {path}")


def load_model(weights: Path, device: torch.device) -> SparkDualHead:
    """Restore a trained ``SparkDualHead``."""
    model = SparkDualHead()
    blob = torch.load(weights, map_location=device, weights_only=False)
    model.load_state_dict(blob["state_dict"])
    model.to(device)
    model.init_detect_strides(device)
    model.eval()
    return model


def print_shape_smoke(model: SparkDualHead, device: torch.device) -> None:
    """Dummy forward: print neck and head tensor shapes for debugging."""
    model.to(device)
    model.init_detect_strides(device)
    dummy = torch.zeros(2, 3, IMG_SIZE, IMG_SIZE, device=device)
    feats, _ = model.forward_neck(dummy)
    log("shape smoke (batch=2):")
    for i, f in enumerate(feats):
        log(f"  neck P{3 + i}  shape={tuple(f.shape)}")
    model.detect_head.train()
    det = parse_det_preds(model.detect_head(feats))
    log(f"  detect boxes  shape={tuple(det['boxes'].shape)}")
    log(f"  detect scores shape={tuple(det['scores'].shape)}")
    rois = torch.tensor([[0, 10, 10, 50, 50], [1, 20, 20, 80, 80]], device=device, dtype=torch.float32)
    tier = tier_logits_from_boxes(model, feats[0], rois)
    log(f"  tier logits   shape={tuple(tier.shape)}")


@torch.no_grad()
def predict_frame(model: SparkDualHead, bgr: np.ndarray, conf: float = NMS_CONF) -> list[dict]:
    """Run one BGR frame; ``box_xyxy`` is in original-image pixels (letterbox undone)."""
    from ultralytics.utils import nms as nms_mod

    dev = next(model.parameters()).device
    h0, w0 = bgr.shape[:2]
    bgr_lb, lb_info = letterbox_bgr_image(bgr, IMG_SIZE)
    rgb = bgr_lb[:, :, ::-1].astype(np.float32) / 255.0
    tensor = torch.from_numpy(np.transpose(rgb, (2, 0, 1))).unsqueeze(0).to(dev)

    feats, _ = model.forward_neck(tensor)
    det_raw = model.detect_head(feats)
    pred = det_raw[0] if isinstance(det_raw, tuple) else det_raw

    detections = nms_mod.non_max_suppression(pred, conf_thres=conf, iou_thres=NMS_IOU, nc=1)[0]
    if detections is None or not len(detections):
        return []

    records: list[dict] = []
    rois: list[list[float]] = []
    for row in detections:
        x1, y1, x2, y2, spark_conf, _cls = row.tolist()
        lb_xyxy = clip_xyxy(np.array([x1, y1, x2, y2]), IMG_SIZE, IMG_SIZE)
        rois.append([0, float(lb_xyxy[0]), float(lb_xyxy[1]), float(lb_xyxy[2]), float(lb_xyxy[3])])
        orig_xyxy = inverse_letterbox_xyxy(lb_xyxy, lb_info)
        orig_xyxy = clip_xyxy(orig_xyxy, w0, h0)
        records.append(
            {
                "box_xyxy": [float(orig_xyxy[0]), float(orig_xyxy[1]), float(orig_xyxy[2]), float(orig_xyxy[3])],
                "spark_conf": float(spark_conf),
            }
        )

    roi_t = torch.tensor(rois, device=dev, dtype=torch.float32)
    logits = tier_logits_from_boxes(model, feats[0], roi_t)
    probs = logits.softmax(dim=1)
    confs, classes = probs.max(dim=1)
    for rec, cls_i, tier_conf in zip(records, classes.tolist(), confs.tolist()):
        rec["tier"] = TIER_NAMES[cls_i]
        rec["tier_conf"] = float(tier_conf)
    return records


@torch.no_grad()
def predict(
    image: str | Path | np.ndarray,
    weights: Path | None = None,
    device: str | int = "cpu",
    conf: float = NMS_CONF,
) -> list[dict]:
    """Load weights once, then run ``predict_frame`` on a single image path or BGR array."""
    dev = torch.device(f"cuda:{device}" if str(device).isdigit() else device)
    wpath = weights or (SPARK_DUALHEAD_WEIGHTS / WEIGHTS_FILE)
    model = load_model(wpath, dev)

    if isinstance(image, (str, Path)):
        bgr = cv2.imread(str(image))
        if bgr is None:
            raise FileNotFoundError(f"cannot read image: {image}")
    else:
        bgr = image
    return predict_frame(model, bgr, conf=conf)


def set_optimizer_lr(optimizer: torch.optim.Optimizer, lr: float) -> None:
    """Update every param group to the same learning rate for this epoch."""
    for group in optimizer.param_groups:
        group["lr"] = lr


def train_loop(
    data_root: Path,
    epochs: int,
    batch_size: int,
    device: str,
    smoke: bool,
) -> int:
    """Train for all ``epochs``; save best val-det to dualhead.pt and final weights to dualhead_last.pt."""
    torch.manual_seed(SEED)
    random.seed(SEED)
    np.random.seed(SEED)

    max_items = 24 if smoke else None
    if smoke:
        epochs = 1
        log("smoke mode: 1 epoch, up to 24 train / 12 val images")

    if not data_root.is_dir():
        log(f"error: missing dataset {data_root} — run: python -m ai.pipeline prepare spark-dataset")
        return 1

    dev = torch.device(f"cuda:{device}" if device.isdigit() else device)
    model = SparkDualHead()
    print_shape_smoke(model, dev)

    train_ds = SparkTiersDataset(data_root, "train", IMG_SIZE, max_items=max_items, augment=True)
    val_max = min(12, max_items) if max_items else None
    val_ds = SparkTiersDataset(data_root, "val", IMG_SIZE, max_items=val_max, augment=False)
    log(
        "train split: augmentation ON (horizontal flip, scale/translate, HSV; mosaic skipped in v2.1)"
    )
    log("val split: letterbox only (no augmentation)")

    train_loader = DataLoader(
        train_ds,
        batch_size=batch_size,
        shuffle=True,
        num_workers=2,
        collate_fn=collate_spark_batch,
        pin_memory=dev.type == "cuda",
    )
    val_loader = DataLoader(
        val_ds,
        batch_size=batch_size,
        shuffle=False,
        num_workers=2,
        collate_fn=collate_spark_batch,
        pin_memory=dev.type == "cuda",
    )

    model.to(dev)
    det_crit = build_detection_loss(model, dev)
    tier_crit = nn.CrossEntropyLoss()
    optimizer = torch.optim.AdamW(model.parameters(), lr=LR)

    best_val = float("inf")
    best_path = SPARK_DUALHEAD_WEIGHTS / WEIGHTS_FILE
    last_path = SPARK_DUALHEAD_WEIGHTS / WEIGHTS_FILE_LAST

    for epoch in range(1, epochs + 1):
        lr = learning_rate_for_epoch(epoch, epochs)
        set_optimizer_lr(optimizer, lr)
        tr_det, tr_tier = run_epoch_train(model, train_loader, det_crit, tier_crit, optimizer, dev)
        va_det, tier_acc = run_epoch_val(model, val_loader, det_crit, tier_crit, dev)
        log(
            f"epoch {epoch}/{epochs}  lr={lr:.6f}  "
            f"train det={tr_det:.4f} tier={tr_tier:.4f}  "
            f"val det={va_det:.4f}  tier_acc={tier_acc:.4f}"
        )
        if va_det < best_val:
            best_val = va_det
            save_checkpoint(model, best_path)

    save_checkpoint(model, last_path)
    if not best_path.is_file():
        save_checkpoint(model, best_path)
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entry: train the dual-head spark model."""
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--epochs", type=int, default=EPOCHS)
    p.add_argument("--device", type=str, default="0")
    p.add_argument("--batch-size", type=int, default=BATCH_SIZE)
    p.add_argument("--smoke", action="store_true", help="1 epoch on a small image subset")
    p.add_argument("--self-test", action="store_true", help="Run letterbox round-trip self-test and exit")
    p.add_argument(
        "--predict-image",
        type=Path,
        default=None,
        help="Optional val image path: run predict() after training",
    )
    args = p.parse_args(argv)

    if args.self_test:
        letterbox_self_test()
        return 0

    code = train_loop(
        SPARK_TIERS_DATA,
        epochs=args.epochs,
        batch_size=args.batch_size,
        device=args.device,
        smoke=args.smoke,
    )
    if code != 0:
        return code

    if args.predict_image and args.predict_image.is_file():
        for rec in predict(args.predict_image, device=args.device):
            log(f"predict: {rec}")
    return 0


if __name__ == "__main__":
    sys.exit(main())