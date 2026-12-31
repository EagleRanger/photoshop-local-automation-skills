from __future__ import annotations

import argparse
import hashlib
import math
import tempfile
import json
import os
from pathlib import Path

from PIL import Image


def save_candidate(image: Image.Image, path: Path, quality: int) -> int:
    options: dict = {
        "format": "JPEG",
        "quality": quality,
        "subsampling": 2,
        "optimize": True,
    }
    if image.info.get("dpi"):
        options["dpi"] = image.info["dpi"]
    if image.info.get("icc_profile"):
        options["icc_profile"] = image.info["icc_profile"]
    if image.info.get("exif"):
        options["exif"] = image.info["exif"]
    image.save(path, **options)
    return path.stat().st_size


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--target-mb", type=float, default=15.0)
    parser.add_argument("--minimum-quality", type=int, default=60)
    parser.add_argument("--maximum-quality", type=int, default=82)
    args = parser.parse_args()

    source = args.source.resolve()
    if args.destination.is_symlink():
        parser.error("Refusing a symlink destination")
    destination = args.destination.resolve()
    Image.MAX_IMAGE_PIXELS = None

    if source == destination or destination.exists() or destination.is_symlink():
        parser.error("Refusing to replace source or existing output; use a new JPEG path")
    if destination.suffix.lower() not in {".jpg",".jpeg"} or not 0 <= args.minimum_quality <= args.maximum_quality <= 100:
        parser.error("Use a JPEG destination and quality 0..100, minimum <= maximum")
    if not math.isfinite(args.target_mb) or args.target_mb <= 0:
        parser.error("Target MB must be a finite positive number")
    target = int(args.target_mb * 1_000_000)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp, Image.open(source) as image:
        image.load()
        low, high = args.minimum_quality, args.maximum_quality
        best = None
        while low <= high:
            q = (low + high) // 2
            candidate = Path(tmp) / f"{q}.jpg"
            size = save_candidate(image, candidate, q)
            item = (abs(size - target), size, q, candidate)
            if best is None or item[:2] < best[:2]:
                best = item
            if size == target: break
            if size < target: low = q + 1
            else: high = q - 1
        _, final_size, quality, file = best
        with Image.open(file) as check:
            check.load()
            if check.format != "JPEG" or check.size != image.size: raise ValueError("Invalid print JPEG")
            result = dict(source=str(source),destination=str(destination),quality=quality,subsampling="4:2:0",
                          target_bytes=target,actual_bytes=final_size,dimensions=check.size,dimensions_match=True,
                          dpi=check.info.get("dpi"))
        with file.open("rb") as f: result["sha256"] = hashlib.file_digest(f,"sha256").hexdigest()
        # Rename on Windows fails on existing output; POSIX hard-link is also no-replace.
        (os.rename if os.name == "nt" else os.link)(file, destination)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["dimensions_match"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
