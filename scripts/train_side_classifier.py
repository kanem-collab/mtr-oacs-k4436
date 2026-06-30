#!/usr/bin/env python3
"""Train a tiny MobileNetV3 left/right camera classifier from OPMS still JPGs."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import torch
import torch.nn as nn
from PIL import Image
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms

REPO_ROOT = Path(__file__).resolve().parents[1]
SIDE_DIR = REPO_ROOT / "data" / "curated" / "side"
sys.path.insert(0, str(Path(__file__).resolve().parent))

from vivit_side import DEFAULT_SIDE_MODEL, SIDE2ID, SideClassifier, companion_jpg_for_video  # noqa: E402


def log(msg: str) -> None:
    print(msg, flush=True)


TRAIN_TRANSFORM = transforms.Compose(
    [
        transforms.Resize(256),
        transforms.RandomResizedCrop(224, scale=(0.85, 1.0)),
        transforms.ColorJitter(brightness=0.15, contrast=0.15, saturation=0.1),
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
    ]
)

VAL_TRANSFORM = transforms.Compose(
    [
        transforms.Resize(256),
        transforms.CenterCrop(224),
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
    ]
)


class SideDataset(Dataset):
    def __init__(self, jsonl_path: Path, repo_root: Path, transform) -> None:
        self.rows = [
            json.loads(line)
            for line in jsonl_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        self.repo_root = repo_root
        self.transform = transform
        self.usable_rows: list[dict] = []
        for row in self.rows:
            jpg = row.get("frame_jpg")
            if jpg and (repo_root / jpg).exists():
                self.usable_rows.append(row)
                continue
            video = repo_root / row["video"]
            companion = companion_jpg_for_video(video)
            if companion is not None:
                row = {**row, "frame_jpg": str(companion.relative_to(repo_root))}
                self.usable_rows.append(row)

    def __len__(self) -> int:
        return len(self.usable_rows)

    def __getitem__(self, idx: int) -> tuple[torch.Tensor, int]:
        row = self.usable_rows[idx]
        img = Image.open(self.repo_root / row["frame_jpg"]).convert("RGB")
        return self.transform(img), SIDE2ID[row["side"]]


def evaluate(model, loader, device) -> tuple[float, float]:
    model.eval()
    correct = 0
    total = 0
    loss_sum = 0.0
    criterion = nn.CrossEntropyLoss()
    with torch.no_grad():
        for x, y in loader:
            x = x.to(device)
            y = y.to(device)
            logits = model(x)
            loss_sum += criterion(logits, y).item() * y.size(0)
            correct += (logits.argmax(dim=-1) == y).sum().item()
            total += y.size(0)
    return loss_sum / max(total, 1), correct / max(total, 1)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--train-jsonl", type=Path, default=SIDE_DIR / "train.jsonl")
    p.add_argument("--val-jsonl", type=Path, default=SIDE_DIR / "val.jsonl")
    p.add_argument("--output-dir", type=Path, default=DEFAULT_SIDE_MODEL)
    p.add_argument("--epochs", type=int, default=3)
    p.add_argument("--batch-size", type=int, default=64)
    p.add_argument("--lr", type=float, default=1e-4)
    p.add_argument("--progress-every", type=int, default=5, help="Log every N train batches.")
    args = p.parse_args()

    if not args.train_jsonl.exists():
        log(f"error: run build_side_manifest.py first ({args.train_jsonl})")
        return 2

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    log(f"[side-train] device={device} source=companion_jpg")

    train_ds = SideDataset(args.train_jsonl, REPO_ROOT, TRAIN_TRANSFORM)
    val_ds = SideDataset(args.val_jsonl, REPO_ROOT, VAL_TRANSFORM)
    log(f"[side-train] usable train={len(train_ds)} val={len(val_ds)}")
    if len(train_ds) < 100:
        log("error: too few JPG samples — rerun build_side_manifest.py")
        return 2

    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True, num_workers=2)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False, num_workers=2)
    log(f"[side-train] batches/epoch={len(train_loader)}")

    model = SideClassifier().to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr)
    criterion = nn.CrossEntropyLoss()

    best_acc = 0.0
    args.output_dir.mkdir(parents=True, exist_ok=True)

    for epoch in range(1, args.epochs + 1):
        model.train()
        epoch_t0 = time.time()
        running = 0.0
        seen = 0
        log(f"[side-train] epoch {epoch}/{args.epochs} starting...")
        for bi, (x, y) in enumerate(train_loader, start=1):
            x = x.to(device)
            y = y.to(device)
            optimizer.zero_grad(set_to_none=True)
            logits = model(x)
            loss = criterion(logits, y)
            loss.backward()
            optimizer.step()
            running += loss.item() * y.size(0)
            seen += y.size(0)
            if bi == 1:
                log(f"[side-train] epoch {epoch} batch 1 ok")
            if args.progress_every > 0 and (
                bi % args.progress_every == 0 or bi == len(train_loader)
            ):
                log(
                    f"[side-train] epoch {epoch}/{args.epochs} "
                    f"batch {bi}/{len(train_loader)} loss={running / max(seen, 1):.4f}"
                )
        val_loss, val_acc = evaluate(model, val_loader, device)
        log(
            f"[side-train] epoch {epoch}/{args.epochs} done in {time.time() - epoch_t0:.0f}s "
            f"train_loss={running / max(seen, 1):.4f} val_loss={val_loss:.4f} val_acc={val_acc:.4f}"
        )
        if val_acc >= best_acc:
            best_acc = val_acc
            torch.save(model.state_dict(), args.output_dir / "side_classifier.pt")
            log(f"[side-train] saved checkpoint val_acc={val_acc:.4f}")

    meta = {
        "model": "mobilenet_v3_small",
        "classes": ["left", "right"],
        "val_acc": round(best_acc, 6),
        "epochs": args.epochs,
        "image_source": "companion_jpg",
        "crop_rule": "left camera -> drop left 50%; right camera -> drop right 50%",
    }
    (args.output_dir / "side_meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    log(f"[side-train] finished best_val_acc={best_acc:.4f} -> {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
