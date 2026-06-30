#!/usr/bin/env python3
"""Grad-CAM saliency maps for ViViT clip classification.

Hooks the tubelet Conv3d projection (first spatiotemporal embedding) and
backprops the target class logit to highlight regions that pushed the prediction.

Outputs per-frame overlays plus a montage grid under --output-dir.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from vivit_labels import DEFAULT_NUM_FRAMES, ID2LABEL, LABEL2ID  # noqa: E402
from vivit_video import read_video_frames  # noqa: E402


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


class TubeletGradCAM:
    """Grad-CAM on VivitTubeletEmbeddings Conv3d output."""

    def __init__(self, model: torch.nn.Module) -> None:
        self.model = model
        self.activations: torch.Tensor | None = None
        self.gradients: torch.Tensor | None = None
        target = model.vivit.embeddings.patch_embeddings.projection
        target.register_forward_hook(self._save_activation)
        target.register_full_backward_hook(self._save_gradient)

    def _save_activation(self, _module, _inputs, output: torch.Tensor) -> None:
        self.activations = output

    def _save_gradient(self, _module, _grad_input, grad_output: tuple[torch.Tensor, ...]) -> None:
        self.gradients = grad_output[0]

    def __call__(
        self,
        pixel_values: torch.Tensor,
        target_class_id: int,
    ) -> np.ndarray:
        """Return CAM shaped (T_tube, H_patch, W_patch), values in [0, 1]."""
        self.model.zero_grad(set_to_none=True)
        outputs = self.model(pixel_values=pixel_values, interpolate_pos_encoding=True)
        score = outputs.logits[0, target_class_id]
        score.backward()

        if self.activations is None or self.gradients is None:
            raise RuntimeError("Grad-CAM hooks did not capture activations/gradients")

        # (B, C, T, H, W)
        grads = self.gradients
        acts = self.activations
        weights = grads.mean(dim=(2, 3, 4), keepdim=True)
        cam = (weights * acts).sum(dim=1)
        cam = torch.relu(cam)[0]  # (T, H, W)

        cam = cam.detach().cpu().float().numpy()
        cam -= cam.min()
        denom = cam.max()
        if denom > 0:
            cam /= denom
        return cam


def cam_to_frame_maps(
    cam: np.ndarray,
    num_frames: int,
    frame_size: tuple[int, int],
) -> list[np.ndarray]:
    """Upsample tubelet CAM to one heatmap per input frame."""
    t_tube, _, _ = cam.shape
    frames_per_tube = max(1, num_frames // t_tube)
    width, height = frame_size
    out: list[np.ndarray] = []
    for frame_idx in range(num_frames):
        tube_idx = min(frame_idx // frames_per_tube, t_tube - 1)
        heat = cam[tube_idx]
        tensor = torch.from_numpy(heat).unsqueeze(0).unsqueeze(0)
        up = F.interpolate(tensor, size=(height, width), mode="bilinear", align_corners=False)
        out.append(up.squeeze().numpy())
    return out


def colorize_cam(cam: np.ndarray) -> np.ndarray:
    """Map float [0,1] HxW to RGB uint8."""
    x = np.clip(cam, 0.0, 1.0)
    r = np.clip(1.5 - np.abs(4.0 * x - 3.0), 0.0, 1.0)
    g = np.clip(1.5 - np.abs(4.0 * x - 2.0), 0.0, 1.0)
    b = np.clip(1.5 - np.abs(4.0 * x - 1.0), 0.0, 1.0)
    return (np.stack([r, g, b], axis=-1) * 255.0).astype(np.uint8)


def overlay(frame_rgb: np.ndarray, heatmap: np.ndarray, alpha: float = 0.45) -> np.ndarray:
    colored = colorize_cam(heatmap)
    blended = (1.0 - alpha) * frame_rgb.astype(np.float32) + alpha * colored.astype(np.float32)
    return np.clip(blended, 0, 255).astype(np.uint8)


def save_montage(frames: list[np.ndarray], out_path: Path, cols: int = 8) -> None:
    if not frames:
        return
    h, w = frames[0].shape[:2]
    rows = (len(frames) + cols - 1) // cols
    canvas = Image.new("RGB", (cols * w, rows * h), color=(24, 24, 24))
    for i, frame in enumerate(frames):
        row, col = divmod(i, cols)
        canvas.paste(Image.fromarray(frame), (col * w, row * h))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, quality=92)


def explain_video(
    *,
    video_path: Path,
    model: torch.nn.Module,
    processor,
    gradcam: TubeletGradCAM,
    device: torch.device,
    out_dir: Path,
    num_frames: int,
    trim_start: float,
    trim_end: float,
    class_name: str | None,
    use_label: str | None,
    alpha: float,
    model_dir: Path,
    auto_crop_side: bool = False,
    side_model=None,
    side_device=None,
) -> dict:
    crop_side = None
    crop_source = None
    if auto_crop_side:
        from vivit_side import frames_with_auto_crop

        frames, crop_side, crop_source = frames_with_auto_crop(
            video_path,
            num_frames=num_frames,
            trim_start_s=trim_start,
            trim_end_s=trim_end,
            side_model=side_model,
            side_device=side_device,
        )
    else:
        frames = read_video_frames(
            video_path,
            num_frames=num_frames,
            trim_start_s=trim_start,
            trim_end_s=trim_end,
        )
    inputs = processor(list(frames), return_tensors="pt")
    pixel_values = inputs["pixel_values"].to(device)

    with torch.no_grad():
        logits = model(pixel_values=pixel_values, interpolate_pos_encoding=True).logits
        probs = torch.softmax(logits, dim=-1)[0]
        pred_id = int(probs.argmax().item())

    if class_name:
        if class_name not in LABEL2ID:
            raise ValueError(f"unknown class {class_name!r}; choose from {list(LABEL2ID)}")
        target_id = LABEL2ID[class_name]
    elif use_label:
        if use_label not in LABEL2ID:
            raise ValueError(f"unknown label {use_label!r}")
        target_id = LABEL2ID[use_label]
    else:
        target_id = pred_id

    pixel_values = pixel_values.detach().requires_grad_(False)
    cam = gradcam(pixel_values, target_id)
    frame_heatmaps = cam_to_frame_maps(cam, len(frames), (frames[0].shape[1], frames[0].shape[0]))

    out_dir.mkdir(parents=True, exist_ok=True)
    overlays: list[np.ndarray] = []
    frame_paths: list[str] = []
    for i, (frame, heat) in enumerate(zip(frames, frame_heatmaps)):
        blended = overlay(frame, heat, alpha=alpha)
        overlays.append(blended)
        frame_path = out_dir / f"frame_{i:02d}_gradcam.jpg"
        Image.fromarray(blended).save(frame_path, quality=92)
        frame_paths.append(str(frame_path.relative_to(out_dir)))

    montage_path = out_dir / "gradcam_montage.jpg"
    save_montage(overlays, montage_path)

    return {
        "video": str(video_path),
        "model_dir": str(model_dir),
        "predicted_class": ID2LABEL[pred_id],
        "predicted_confidence": round(float(probs[pred_id].item()), 4),
        "gradcam_target_class": ID2LABEL[target_id],
        "gradcam_target_confidence": round(float(probs[target_id].item()), 4),
        "cam_shape_tubelet": list(cam.shape),
        "num_frames": len(frames),
        "output_dir": str(out_dir),
        "montage": str(montage_path),
        "frames": frame_paths,
        "probabilities": {
            ID2LABEL[i]: round(float(probs[i].item()), 4) for i in range(len(probs))
        },
        "auto_crop_side": auto_crop_side,
        "crop_side": crop_side,
        "crop_source": crop_source,
    }


def load_settings(model_dir: Path) -> dict:
    trim_start, trim_end, num_frames = 1.0, 1.0, DEFAULT_NUM_FRAMES
    meta_path = model_dir / "training_meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        trim_start = meta.get("trim_start_s", trim_start)
        trim_end = meta.get("trim_end_s", trim_end)
        num_frames = meta.get("num_frames", num_frames)
    return {"trim_start": trim_start, "trim_end": trim_end, "num_frames": num_frames}


def predict_class(
    *,
    video_path: Path,
    model: torch.nn.Module,
    processor,
    device: torch.device,
    num_frames: int,
    trim_start: float,
    trim_end: float,
    auto_crop_side: bool = False,
    side_model=None,
    side_device=None,
) -> str:
    if auto_crop_side:
        from vivit_side import frames_with_auto_crop

        frames, _side, _src = frames_with_auto_crop(
            video_path,
            num_frames=num_frames,
            trim_start_s=trim_start,
            trim_end_s=trim_end,
            side_model=side_model,
            side_device=side_device,
        )
    else:
        frames = read_video_frames(
            video_path,
            num_frames=num_frames,
            trim_start_s=trim_start,
            trim_end_s=trim_end,
        )
    inputs = processor(list(frames), return_tensors="pt")
    pixel_values = inputs["pixel_values"].to(device)
    with torch.no_grad():
        logits = model(pixel_values=pixel_values, interpolate_pos_encoding=True).logits
        pred_id = int(logits.argmax(dim=-1).item())
    return ID2LABEL[pred_id]


def batch_out_dir(batch_root: Path, event_id: str, ground_truth: str, predicted_class: str) -> Path:
    bucket = "correct" if predicted_class == ground_truth else "wrong"
    return batch_root / ground_truth / bucket / str(event_id)


def find_existing_batch_dir(batch_root: Path, event_id: str, ground_truth: str) -> Path | None:
    for bucket in ("correct", "wrong"):
        candidate = batch_root / ground_truth / bucket / str(event_id)
        if (candidate / "gradcam_summary.json").exists():
            return candidate
    return None


def run_batch(args: argparse.Namespace) -> int:
    from transformers import VivitForVideoClassification, VivitImageProcessor

    test_jsonl = args.test_jsonl.resolve()
    if not test_jsonl.exists():
        log(f"error: not found: {test_jsonl}")
        return 2
    if not args.model_dir.exists():
        log(f"error: model not found: {args.model_dir}")
        return 2

    rows = [
        json.loads(line)
        for line in test_jsonl.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    settings = load_settings(args.model_dir)
    trim_start = args.trim_start if args.trim_start is not None else settings["trim_start"]
    trim_end = args.trim_end if args.trim_end is not None else settings["trim_end"]
    num_frames = args.num_frames if args.num_frames is not None else settings["num_frames"]

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    processor = VivitImageProcessor.from_pretrained(args.model_dir)
    model = VivitForVideoClassification.from_pretrained(args.model_dir).to(device)
    model.eval()
    gradcam = TubeletGradCAM(model)

    side_model, side_device = None, None
    if args.auto_crop_side:
        from vivit_side import load_side_model

        side_model, _meta, side_device = load_side_model(args.side_model_dir)

    batch_root = args.output_root.resolve() if args.output_root else None
    batch_report: list[dict] = []
    errors: list[dict] = []
    skipped = 0
    done = 0

    log(
        f"[vivit-gradcam] batch clips={len(rows)} model={args.model_dir.name} "
        f"device={device} trim={trim_start}s..{trim_end}s frames={num_frames}"
    )

    for i, row in enumerate(rows, start=1):
        video_path = (REPO_ROOT / row["video"]).resolve()
        event_id = row.get("event_id", video_path.stem)
        ground_truth = row.get("label", "")

        if args.output_root:
            batch_root = args.output_root.resolve()
            existing = find_existing_batch_dir(batch_root, event_id, ground_truth)
            if args.skip_existing and existing is not None:
                skipped += 1
                if args.progress_every > 0 and (i % args.progress_every == 0 or i == len(rows)):
                    log(f"[vivit-gradcam] {i}/{len(rows)} skipped={skipped} done={done} errors={len(errors)}")
                continue
        elif args.output_dir:
            out_dir = args.output_dir.resolve() / str(event_id)
            summary_path = out_dir / "gradcam_summary.json"
            if args.skip_existing and summary_path.exists():
                skipped += 1
                if args.progress_every > 0 and (i % args.progress_every == 0 or i == len(rows)):
                    log(f"[vivit-gradcam] {i}/{len(rows)} skipped={skipped} done={done} errors={len(errors)}")
                continue
        else:
            out_dir = video_path.parent / f"{video_path.stem}_gradcam"
            summary_path = out_dir / "gradcam_summary.json"
            if args.skip_existing and summary_path.exists():
                skipped += 1
                if args.progress_every > 0 and (i % args.progress_every == 0 or i == len(rows)):
                    log(f"[vivit-gradcam] {i}/{len(rows)} skipped={skipped} done={done} errors={len(errors)}")
                continue

        if not video_path.exists():
            errors.append({"event_id": event_id, "video": str(video_path), "error": "not found"})
            continue

        try:
            if args.output_root:
                predicted_class = predict_class(
                    video_path=video_path,
                    model=model,
                    processor=processor,
                    device=device,
                    num_frames=num_frames,
                    trim_start=trim_start,
                    trim_end=trim_end,
                    auto_crop_side=args.auto_crop_side,
                    side_model=side_model,
                    side_device=side_device,
                )
                out_dir = batch_out_dir(batch_root, event_id, ground_truth, predicted_class)
            summary = explain_video(
                video_path=video_path,
                model=model,
                processor=processor,
                gradcam=gradcam,
                device=device,
                out_dir=out_dir,
                num_frames=num_frames,
                trim_start=trim_start,
                trim_end=trim_end,
                class_name=args.class_name,
                use_label=row.get("label") if args.use_label else None,
                alpha=args.alpha,
                model_dir=args.model_dir,
                auto_crop_side=args.auto_crop_side,
                side_model=side_model,
                side_device=side_device,
            )
            summary["event_id"] = event_id
            summary["ground_truth"] = ground_truth
            summary_path = out_dir / "gradcam_summary.json"
            summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
            batch_report.append(summary)
            done += 1
            if args.progress_every > 0 and (i % args.progress_every == 0 or i == len(rows)):
                log(f"[vivit-gradcam] {i}/{len(rows)} skipped={skipped} done={done} errors={len(errors)}")
        except Exception as exc:  # noqa: BLE001
            errors.append({"event_id": event_id, "video": str(video_path), "error": str(exc)})

    report_dir = batch_root if args.output_root else (REPO_ROOT / "data/curated/vivit/gradcam")
    report_dir.mkdir(parents=True, exist_ok=True)
    batch_summary = {
        "model_dir": str(args.model_dir),
        "test_jsonl": str(test_jsonl),
        "total": len(rows),
        "done": done,
        "skipped": skipped,
        "errors": errors,
        "results": batch_report,
    }
    report_path = report_dir / "batch_summary.json"
    report_path.write_text(json.dumps(batch_summary, indent=2) + "\n", encoding="utf-8")
    log(f"[vivit-gradcam] finished done={done} skipped={skipped} errors={len(errors)}")
    log(f"[vivit-gradcam] batch report -> {report_path}")

    if args.json:
        print(json.dumps(batch_summary, indent=2))
    return 1 if errors and done == 0 else 0


def main() -> int:
    from transformers import VivitForVideoClassification, VivitImageProcessor

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("video", type=Path, nargs="?", help="Path to .mp4 clip")
    p.add_argument(
        "--test-jsonl",
        type=Path,
        default=None,
        help="Run Grad-CAM on every clip listed in this manifest (e.g. test split)",
    )
    p.add_argument(
        "--model-dir",
        type=Path,
        default=REPO_ROOT / "models" / "vivit-ohl-v2",
        help="Fine-tuned model directory",
    )
    p.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Directory for overlays (default: <video_stem>_gradcam next to clip)",
    )
    p.add_argument(
        "--output-root",
        type=Path,
        default=REPO_ROOT / "data/curated/vivit/gradcam",
        help="Root directory for batch outputs ({class}/{correct|wrong}/{event_id})",
    )
    p.add_argument("--num-frames", type=int, default=None)
    p.add_argument("--trim-start", type=float, default=None)
    p.add_argument("--trim-end", type=float, default=None)
    p.add_argument(
        "--class",
        dest="class_name",
        default=None,
        help="Target class for Grad-CAM (default: model's top prediction)",
    )
    p.add_argument(
        "--use-label",
        action="store_true",
        help="With --test-jsonl: Grad-CAM for the ground-truth label instead of prediction",
    )
    p.add_argument("--skip-existing", action="store_true", help="Skip clips that already have gradcam_summary.json")
    p.add_argument("--progress-every", type=int, default=10)
    p.add_argument("--alpha", type=float, default=0.45, help="Heatmap overlay opacity")
    p.add_argument("--auto-crop-side", action="store_true")
    p.add_argument("--side-model-dir", type=Path, default=REPO_ROOT / "models" / "vivit-side-v1")
    p.add_argument("--json", action="store_true", help="Also print summary JSON to stdout")
    args = p.parse_args()

    if args.test_jsonl:
        return run_batch(args)

    if args.video is None:
        log("error: provide a video path or --test-jsonl")
        return 2

    if not args.model_dir.exists():
        log(f"error: model not found: {args.model_dir}")
        return 2

    video_path = args.video.resolve()
    if not video_path.exists():
        log(f"error: not found: {video_path}")
        return 2

    settings = load_settings(args.model_dir)
    trim_start = args.trim_start if args.trim_start is not None else settings["trim_start"]
    trim_end = args.trim_end if args.trim_end is not None else settings["trim_end"]
    num_frames = args.num_frames if args.num_frames is not None else settings["num_frames"]

    out_dir = args.output_dir
    if out_dir is None:
        out_dir = video_path.parent / f"{video_path.stem}_gradcam"
    out_dir = out_dir.resolve()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    processor = VivitImageProcessor.from_pretrained(args.model_dir)
    model = VivitForVideoClassification.from_pretrained(args.model_dir).to(device)
    model.eval()
    gradcam = TubeletGradCAM(model)

    side_model, side_device = None, None
    if args.auto_crop_side:
        from vivit_side import load_side_model

        side_model, _meta, side_device = load_side_model(args.side_model_dir)

    log(f"[vivit-gradcam] video={video_path.name} model={args.model_dir.name} device={device}")
    summary = explain_video(
        video_path=video_path,
        model=model,
        processor=processor,
        gradcam=gradcam,
        device=device,
        out_dir=out_dir,
        num_frames=num_frames,
        trim_start=trim_start,
        trim_end=trim_end,
        class_name=args.class_name,
        use_label=None,
        alpha=args.alpha,
        model_dir=args.model_dir,
        auto_crop_side=args.auto_crop_side,
        side_model=side_model,
        side_device=side_device,
    )
    summary_path = out_dir / "gradcam_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    log(f"[vivit-gradcam] target={summary['gradcam_target_class']} pred={summary['predicted_class']}")
    log(f"[vivit-gradcam] wrote {summary['num_frames']} frames + montage -> {out_dir}")

    if args.json:
        print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
