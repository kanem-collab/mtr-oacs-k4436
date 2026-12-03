#!/usr/bin/env python3
"""Build or compare MD5 manifests of curated frame JPGs."""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path


def build_manifest(frames_root: Path) -> dict[str, str]:
    manifest: dict[str, str] = {}
    for jpg in sorted(frames_root.rglob("*.jpg")):
        rel = jpg.relative_to(frames_root).as_posix()
        h = hashlib.md5(jpg.read_bytes()).hexdigest()
        manifest[rel] = h
    return manifest


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("frames_root", type=Path, help="e.g. data/curated/frames")
    p.add_argument("--compare", type=Path, help="Other manifest file to diff against")
    p.add_argument("-o", "--output", type=Path, help="Write manifest TSV (relpath\\tmd5)")
    args = p.parse_args()

    root = args.frames_root.resolve()
    if not root.is_dir():
        print(f"error: not a directory: {root}", file=sys.stderr)
        return 1

    manifest = build_manifest(root)
    print(f"{root}: {len(manifest)} jpgs")

    if args.output:
        lines = [f"{k}\t{v}" for k, v in sorted(manifest.items())]
        args.output.write_text("\n".join(lines) + ("\n" if lines else ""))
        print(f"wrote {args.output}")

    if args.compare:
        other: dict[str, str] = {}
        for line in args.compare.read_text().splitlines():
            if not line.strip():
                continue
            rel, md5 = line.split("\t", 1)
            other[rel] = md5
        only_a = sorted(set(manifest) - set(other))
        only_b = sorted(set(other) - set(manifest))
        hash_mismatch = sorted(k for k in manifest if k in other and manifest[k] != other[k])
        print(f"compare vs {args.compare}:")
        print(f"  only in A: {len(only_a)}")
        print(f"  only in B: {len(only_b)}")
        print(f"  hash mismatch: {len(hash_mismatch)}")
        if only_a:
            print("  sample only A:", only_a[:5])
        if only_b:
            print("  sample only B:", only_b[:5])
        if hash_mismatch:
            print("  sample mismatch:", hash_mismatch[:5])
        return 0 if not only_a and not only_b and not hash_mismatch else 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
