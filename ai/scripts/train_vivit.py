#!/usr/bin/env python3
"""Fine-tune Hugging Face ViViT for OHL clip classification (3 classes)."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import torch
from torch.utils.data import Dataset

REPO_ROOT = Path(__file__).resolve().parents[2]
VIVIT_DIR = REPO_ROOT / "data" / "curated" / "vivit"
sys.path.insert(0, str(Path(__file__).resolve().parent))

from vivit_labels import (  # noqa: E402
    DEFAULT_MODEL,
    DEFAULT_NUM_FRAMES,
    DEMO_CLASSES,
    ID2LABEL,
    LABEL2ID,
)
from vivit_video import read_video_frames  # noqa: E402


def log(msg: str) -> None:
    print(msg, flush=True)


def load_side_model_if_needed(auto_crop: bool, side_model_dir: Path | None):
    if not auto_crop:
        return None, None
    from vivit_side import load_side_model

    model, _meta, device = load_side_model(side_model_dir)
    return model, device


class ClipDataset(Dataset):
    def __init__(
        self,
        jsonl_path: Path,
        image_processor,
        num_frames: int,
        trim_start_s: float,
        trim_end_s: float,
        repo_root: Path,
        verbose: bool = False,
        auto_crop_side: bool = False,
        side_model=None,
        side_device=None,
        frame_cache: Path | None = None,
        require_frame_cache: bool = False,
    ) -> None:
        self.rows = [
            json.loads(line)
            for line in jsonl_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        self.image_processor = image_processor
        self.num_frames = num_frames
        self.trim_start_s = trim_start_s
        self.trim_end_s = trim_end_s
        self.repo_root = repo_root
        self.verbose = verbose
        self.auto_crop_side = auto_crop_side
        self.side_model = side_model
        self.side_device = side_device
        self.frame_cache = frame_cache
        self.require_frame_cache = require_frame_cache
        self._load_count = 0

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, idx: int) -> dict:
        last_err: Exception | None = None
        for attempt in range(5):
            row = self.rows[(idx + attempt) % len(self.rows)]
            video_path = self.repo_root / row["video"]
            try:
                if self.verbose and self._load_count < 3:
                    log(f"[vivit]   decoding {row['event_id']} ({video_path.name}) ...")
                t0 = time.time()
                if self.frame_cache:
                    from vivit_frame_cache import cache_npz_path, load_cached_frames

                    cache_path = cache_npz_path(self.frame_cache, row["event_id"])
                    if cache_path.exists():
                        frames = load_cached_frames(self.frame_cache, row["event_id"])
                    elif self.require_frame_cache:
                        raise FileNotFoundError(f"missing cache for {row['event_id']}: {cache_path}")
                    elif self.auto_crop_side:
                        from vivit_side import frames_with_auto_crop

                        frames, _side, _src = frames_with_auto_crop(
                            video_path,
                            num_frames=self.num_frames,
                            trim_start_s=self.trim_start_s,
                            trim_end_s=self.trim_end_s,
                            side_model=self.side_model,
                            side_device=self.side_device,
                        )
                    else:
                        frames = read_video_frames(
                            video_path,
                            num_frames=self.num_frames,
                            trim_start_s=self.trim_start_s,
                            trim_end_s=self.trim_end_s,
                        )
                elif self.auto_crop_side:
                    from vivit_side import frames_with_auto_crop

                    frames, _side, _src = frames_with_auto_crop(
                        video_path,
                        num_frames=self.num_frames,
                        trim_start_s=self.trim_start_s,
                        trim_end_s=self.trim_end_s,
                        side_model=self.side_model,
                        side_device=self.side_device,
                    )
                else:
                    frames = read_video_frames(
                        video_path,
                        num_frames=self.num_frames,
                        trim_start_s=self.trim_start_s,
                        trim_end_s=self.trim_end_s,
                    )
                inputs = self.image_processor(list(frames), return_tensors="pt")
                self._load_count += 1
                if self.verbose and self._load_count <= 3:
                    log(f"[vivit]   decoded {row['event_id']} in {time.time() - t0:.1f}s")
                return {
                    "pixel_values": inputs["pixel_values"].squeeze(0),
                    "labels": row["label_id"],
                    "event_id": row["event_id"],
                }
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                log(f"[vivit]   skip {row['event_id']}: {exc}")
                continue
        raise RuntimeError(f"failed to load clip after retries: {last_err}")


def collate(batch: list[dict]) -> dict:
    return {
        "pixel_values": torch.stack([b["pixel_values"] for b in batch]),
        "labels": torch.tensor([b["labels"] for b in batch], dtype=torch.long),
    }


def save_checkpoint(
    model,
    image_processor,
    checkpoint_dir: Path,
    *,
    epoch: int,
    model_id: str,
    train_loss: float,
    val_loss: float | None,
    val_acc: float | None,
    trim_start: float,
    trim_end: float,
    num_frames: int,
    is_best: bool = False,
    auto_crop_side: bool = False,
    frame_cache: str | None = None,
    classes: list[str] | None = None,
) -> None:
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(checkpoint_dir)
    image_processor.save_pretrained(checkpoint_dir)
    meta = {
        "model_id": model_id,
        "epoch": epoch,
        "classes": classes or DEMO_CLASSES,
        "trim_start_s": trim_start,
        "trim_end_s": trim_end,
        "num_frames": num_frames,
        "auto_crop_side": auto_crop_side,
        "frame_cache": frame_cache,
        "train_loss": round(train_loss, 6),
        "val_loss": round(val_loss, 6) if val_loss is not None else None,
        "val_acc": round(val_acc, 6) if val_acc is not None else None,
        "is_best": is_best,
        "saved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    (checkpoint_dir / "training_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


def evaluate(model, loader, device, progress_every: int = 0) -> tuple[float, float]:
    model.eval()
    correct = 0
    total = 0
    loss_sum = 0.0
    n_batches = len(loader)
    t0 = time.time()
    with torch.no_grad():
        for bi, batch in enumerate(loader, start=1):
            pixel_values = batch["pixel_values"].to(device)
            labels = batch["labels"].to(device)
            outputs = model(pixel_values=pixel_values, labels=labels, interpolate_pos_encoding=True)
            loss_sum += outputs.loss.item() * labels.size(0)
            preds = outputs.logits.argmax(dim=-1)
            correct += (preds == labels).sum().item()
            total += labels.size(0)
            if progress_every > 0 and (bi % progress_every == 0 or bi == n_batches):
                log(
                    f"[vivit]     val {bi}/{n_batches} "
                    f"acc={correct / max(total, 1):.3f} elapsed={time.time() - t0:.0f}s"
                )
    return loss_sum / max(total, 1), correct / max(total, 1)


def main() -> int:
    from torch.utils.data import DataLoader
    from transformers import VivitForVideoClassification, VivitImageProcessor

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--train-jsonl", type=Path, default=VIVIT_DIR / "train.jsonl")
    p.add_argument("--val-jsonl", type=Path, default=VIVIT_DIR / "val.jsonl")
    p.add_argument("--output-dir", type=Path, default=REPO_ROOT / "models" / "vivit-ohl-v1")
    p.add_argument("--epochs", type=int, default=5)
    p.add_argument("--batch-size", type=int, default=2)
    p.add_argument("--lr", type=float, default=2e-5)
    p.add_argument("--num-frames", type=int, default=DEFAULT_NUM_FRAMES)
    p.add_argument("--trim-start", type=float, default=1.0)
    p.add_argument("--trim-end", type=float, default=1.0)
    p.add_argument(
        "--num-workers",
        type=int,
        default=0,
        help="DataLoader workers (0 avoids opaque decode errors in workers).",
    )
    p.add_argument(
        "--progress-every",
        type=int,
        default=10,
        help="Print a training progress line every N batches (default: 10).",
    )
    p.add_argument(
        "--auto-crop-side",
        action="store_true",
        help="Detect left/right camera and crop outer 50%% (overlay/sun edge).",
    )
    p.add_argument(
        "--side-model-dir",
        type=Path,
        default=REPO_ROOT / "models" / "vivit-side-v1",
    )
    p.add_argument(
        "--frame-cache",
        type=Path,
        default=None,
        help="Load pre-extracted .npz frames from extract_vivit_frames.py",
    )
    p.add_argument(
        "--require-frame-cache",
        action="store_true",
        help="Fail if a clip is missing from --frame-cache",
    )
    p.add_argument(
        "--taxonomy",
        action="store_true",
        help="Use 20-class OACS taxonomy (data/curated/taxonomy/vivit manifests).",
    )
    args = p.parse_args()

    classes = DEMO_CLASSES
    label2id = LABEL2ID
    id2label = ID2LABEL
    if args.taxonomy:
        from taxonomy_vivit_labels import (  # noqa: WPS433
            ID2LABEL as T_ID2LABEL,
            LABEL2ID as T_LABEL2ID,
            TAXONOMY_CLASSES,
        )

        classes = TAXONOMY_CLASSES
        label2id = T_LABEL2ID
        id2label = T_ID2LABEL

    if not args.train_jsonl.exists():
        log(f"error: run scripts/build_vivit_manifest.py first ({args.train_jsonl})")
        return 2

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    log(f"[vivit] device={device} model={args.model}")

    log("[vivit] loading image processor + model weights...")
    image_processor = VivitImageProcessor.from_pretrained(args.model)
    model = VivitForVideoClassification.from_pretrained(
        args.model,
        num_labels=len(classes),
        id2label=id2label,
        label2id=label2id,
        ignore_mismatched_sizes=True,
    ).to(device)
    log("[vivit] model ready")

    side_model, side_device = load_side_model_if_needed(
        args.auto_crop_side and not args.frame_cache,
        args.side_model_dir,
    )
    if args.frame_cache:
        log(f"[vivit] frame cache enabled → {args.frame_cache}")
    elif args.auto_crop_side:
        log("[vivit] auto-crop-side enabled (outer 50% removed per camera side)")

    frame_cache_str = str(args.frame_cache) if args.frame_cache else None
    ds_kwargs = dict(
        auto_crop_side=args.auto_crop_side,
        side_model=side_model,
        side_device=side_device,
        frame_cache=args.frame_cache,
        require_frame_cache=args.require_frame_cache,
    )
    train_ds = ClipDataset(
        args.train_jsonl,
        image_processor,
        args.num_frames,
        args.trim_start,
        args.trim_end,
        REPO_ROOT,
        verbose=True,
        **ds_kwargs,
    )
    val_ds = (
        ClipDataset(
            args.val_jsonl,
            image_processor,
            args.num_frames,
            args.trim_start,
            args.trim_end,
            REPO_ROOT,
            verbose=False,
            **ds_kwargs,
        )
        if args.val_jsonl.exists()
        else None
    )

    train_loader = DataLoader(
        train_ds,
        batch_size=args.batch_size,
        shuffle=True,
        num_workers=args.num_workers,
        collate_fn=collate,
        pin_memory=device.type == "cuda",
    )
    val_loader = (
        DataLoader(
            val_ds,
            batch_size=args.batch_size,
            shuffle=False,
            num_workers=args.num_workers,
            collate_fn=collate,
            pin_memory=device.type == "cuda",
        )
        if val_ds
        else None
    )

    n_train_batches = len(train_loader)
    n_val_batches = len(val_loader) if val_loader else 0
    log(
        f"[vivit] train={len(train_ds)} clips ({n_train_batches} batches/epoch) "
        f"val={len(val_ds) if val_ds else 0} clips ({n_val_batches} batches)"
    )
    log(
        f"[vivit] trim={args.trim_start}s..{args.trim_end}s | "
        f"{args.num_frames} frames/clip | batch={args.batch_size} | lr={args.lr}"
    )
    if args.frame_cache:
        log(
            "[vivit] using pre-extracted frame cache — batches should be much faster "
            "(no per-epoch ffmpeg decode)"
        )
    else:
        log(
            "[vivit] first batch is slow (ffmpeg decode 32 frames + ViViT forward on 1080p) — "
            "expect 30-90s before the first progress line"
        )

    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    best_acc = 0.0
    args.output_dir.mkdir(parents=True, exist_ok=True)
    epochs_dir = args.output_dir / "epochs"

    for epoch in range(1, args.epochs + 1):
        model.train()
        epoch_t0 = time.time()
        running_loss = 0.0
        seen = 0
        log(f"[vivit] epoch {epoch}/{args.epochs} — training...")

        for bi, batch in enumerate(train_loader, start=1):
            batch_t0 = time.time()
            if bi == 1:
                log("[vivit]   loading batch 1 (decode + forward)...")

            pixel_values = batch["pixel_values"].to(device)
            labels = batch["labels"].to(device)
            optimizer.zero_grad(set_to_none=True)
            outputs = model(pixel_values=pixel_values, labels=labels, interpolate_pos_encoding=True)
            outputs.loss.backward()
            optimizer.step()

            bs = labels.size(0)
            running_loss += outputs.loss.item() * bs
            seen += bs
            batch_dt = time.time() - batch_t0

            if bi == 1:
                log(f"[vivit]   batch 1 done in {batch_dt:.1f}s — training is running")

            if args.progress_every > 0 and (bi % args.progress_every == 0 or bi == n_train_batches):
                avg_loss = running_loss / max(seen, 1)
                elapsed = time.time() - epoch_t0
                rate = bi / elapsed if elapsed > 0 else 0.0
                eta = (n_train_batches - bi) / rate if rate > 0 else 0.0
                log(
                    f"[vivit]   train {bi}/{n_train_batches} "
                    f"loss={avg_loss:.4f} batch={batch_dt:.1f}s "
                    f"elapsed={elapsed:.0f}s eta={eta:.0f}s"
                )

        train_loss = running_loss / max(seen, 1)
        val_loss: float | None = None
        val_acc: float | None = None
        msg = f"[vivit] epoch {epoch}/{args.epochs} train_loss={train_loss:.4f}"

        if val_loader:
            log(f"[vivit] epoch {epoch}/{args.epochs} — validating...")
            val_loss, val_acc = evaluate(
                model, val_loader, device, progress_every=max(25, args.progress_every * 2)
            )
            msg += f" val_loss={val_loss:.4f} val_acc={val_acc:.3f}"

        epoch_dir = epochs_dir / f"epoch-{epoch:02d}"
        is_best = val_acc is not None and val_acc > best_acc
        save_checkpoint(
            model,
            image_processor,
            epoch_dir,
            epoch=epoch,
            model_id=args.model,
            train_loss=train_loss,
            val_loss=val_loss,
            val_acc=val_acc,
            trim_start=args.trim_start,
            trim_end=args.trim_end,
            num_frames=args.num_frames,
            is_best=is_best,
            auto_crop_side=args.auto_crop_side,
            frame_cache=frame_cache_str,
            classes=classes,
        )
        log(f"[vivit]   saved epoch checkpoint → {epoch_dir}")

        if is_best:
            best_acc = val_acc  # type: ignore[assignment]
            log(f"[vivit]   new best val_acc={best_acc:.3f} — copying to {args.output_dir}")
            save_checkpoint(
                model,
                image_processor,
                args.output_dir,
                epoch=epoch,
                model_id=args.model,
                train_loss=train_loss,
                val_loss=val_loss,
                val_acc=val_acc,
                trim_start=args.trim_start,
                trim_end=args.trim_end,
                num_frames=args.num_frames,
                is_best=True,
                auto_crop_side=args.auto_crop_side,
                frame_cache=frame_cache_str,
                classes=classes,
            )

        msg += f" ({time.time() - epoch_t0:.1f}s)"
        log(msg)

    if val_loader is None:
        save_checkpoint(
            model,
            image_processor,
            args.output_dir,
            epoch=args.epochs,
            model_id=args.model,
            train_loss=train_loss,
            val_loss=None,
            val_acc=None,
            trim_start=args.trim_start,
            trim_end=args.trim_end,
            num_frames=args.num_frames,
            auto_crop_side=args.auto_crop_side,
            frame_cache=frame_cache_str,
            classes=classes,
        )

    log(f"[vivit] done — best checkpoint: {args.output_dir}")
    log(f"[vivit] per-epoch checkpoints: {epochs_dir}/epoch-XX")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
