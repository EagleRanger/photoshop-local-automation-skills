from __future__ import annotations

import argparse
import math
from pathlib import Path
from runpy import run_path

from PIL import Image, ImageDraw, ImageFont

staged_new = run_path(str(Path(__file__).resolve().with_name("staged_file.py")))["staged_new"]


def checker(size: tuple[int, int], cell: int = 24) -> Image.Image:
    image = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(image)
    for y in range(0, size[1], cell):
        for x in range(0, size[0], cell):
            if (x // cell + y // cell) % 2:
                draw.rectangle((x, y, x + cell - 1, y + cell - 1), fill=(220, 220, 220))
    return image


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("layers_dir", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--thumb", type=int, default=420)
    parser.add_argument("--columns", type=int, default=3)
    args = parser.parse_args()
    root = args.layers_dir.resolve()
    layers = root / "layers" if (root / "layers").is_dir() else root
    paths = sorted(layers.glob("*.png"))
    if not paths:
        raise RuntimeError("No PNG outputs found")
    if layers != root:
        paths.extend(sorted((root / "full").glob("*.png")))
    if args.output.exists() or args.output.resolve().parent in {layers, root / "full"}:
        raise ValueError("Create the contact sheet outside the inputs at a new path")
    if args.thumb <= 0 or args.columns <= 0: parser.error("thumb and columns must be positive")
    rows=math.ceil(len(paths)/args.columns)
    sheet=Image.new("RGB",(args.columns*args.thumb,rows*(args.thumb+44)),"white")
    board=checker((args.thumb,args.thumb))
    font=ImageFont.load_default()
    for number, path in enumerate(paths, 1):
        with Image.open(path) as opened:
            rgba = opened.convert("RGBA")
            rgba.thumbnail((args.thumb, args.thumb), Image.Resampling.LANCZOS)
            col=(number-1)%args.columns*args.thumb
            row=(number-1)//args.columns*(args.thumb+44)
            sheet.paste(board,(col,row))
            x = (args.thumb - rgba.width) // 2
            y = (args.thumb - rgba.height) // 2
            sheet.paste(rgba,(col+x,row+y),rgba)
            label = "FULL" if path.parent != layers else f"{number:03d}"
            caption=Image.new("RGB",(args.thumb,44),"white")
            ImageDraw.Draw(caption).text((8,10),f"{label}  {path.name}",fill="black",font=font)
            sheet.paste(caption,(col,row+args.thumb))
    with staged_new(args.output) as new:
        sheet.save(new,quality=92,subsampling=0)
    print(args.output.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
