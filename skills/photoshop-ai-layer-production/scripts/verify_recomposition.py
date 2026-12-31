from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path
from runpy import run_path

from PIL import Image, ImageChops

# Resolve the packaged sibling even when Python -I omits the script directory.
staged_new = run_path(str(Path(__file__).resolve().with_name("staged_file.py")))["staged_new"]


def composites(paths: list[Path], size: tuple[int, int]) -> tuple[Image.Image, Image.Image]:
    # Reverse the traversal, not the association: Pillow rounds each blend.
    # Cache only the last layers that fit (the first inputs on the return pass).
    capacity = (64 * 1024**2) // (4 * size[0] * size[1])
    cache = {}
    def blend(indices, returning):
        result = Image.new("RGBA", size)
        for i in indices:
            layer = cache.pop(i, None)
            if layer is None:
                with Image.open(paths[i]) as opened:
                    if opened.size != size or opened.mode != "RGBA":
                        raise ValueError(f"Expected RGBA {size}: {paths[i]}")
                    layer = opened.copy()
                if not returning and i >= len(paths) - capacity:
                    cache[i] = layer
            result = Image.alpha_composite(result, layer)
        return result
    return blend(range(len(paths)), False), blend(reversed(range(len(paths))), True)


def error(a: Image.Image, b: Image.Image) -> float:
    if a.mode != "RGBA" or b.mode != "RGBA" or a.size != b.size: raise ValueError("Expected matching RGBA images")
    # Each histogram lane contributes the absolute error of one channel, including alpha.
    with ImageChops.difference(a,b) as delta:
        total = sum((i % 256) * n for i,n in enumerate(delta.histogram()))
    return total / (4 * a.width * a.height)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("layers_dir", type=Path)
    parser.add_argument("full_image", type=Path)
    parser.add_argument("output_composite", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    paths = sorted(args.layers_dir.glob("*.png"))
    if not paths:
        raise RuntimeError("No layer PNG files found")
    report_path = args.report or args.output_composite.with_suffix(".json")
    if any(p.exists() or p.resolve().parent == args.layers_dir.resolve()
           for p in (args.output_composite, report_path)) or report_path.resolve() == args.output_composite.resolve():
        raise ValueError("Use distinct new output paths outside the layer directory")
    if args.full_image.resolve() in {p.resolve() for p in paths}:
        raise ValueError("Keep the regenerated full image separate from the layers")
    with Image.open(args.full_image) as opened:
        full = opened.convert("RGBA")
    forward, backward = composites(paths, full.size)
    forward_error = error(forward, full)
    reverse_error = error(backward, full)
    # v1 compares and reports float32 means. Round just the two scalars,
    # not whole pixel planes. Keep the existing ascending tie-break.
    forward_error, reverse_error = struct.unpack("ff", struct.pack("ff", forward_error, reverse_error))
    best = forward if forward_error <= reverse_error else backward
    order = "filename_ascending_bottom_to_top" if forward_error <= reverse_error else "filename_descending_bottom_to_top"
    with staged_new(report_path) as receipt, staged_new(args.output_composite) as stage:
        best.save(stage)
        with stage.open("rb") as f: digest=hashlib.file_digest(f,"sha256").hexdigest()
        report={"schema":"qwen_recomposition_check_v1","layer_count":len(paths),"forward_mae":forward_error,
                "reverse_mae":reverse_error,"selected_order":order,"composite":str(args.output_composite.resolve()),
                "composite_sha256":digest}
        receipt.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
