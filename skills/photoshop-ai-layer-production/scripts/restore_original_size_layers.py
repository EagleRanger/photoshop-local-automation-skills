from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
from pathlib import Path

from PIL import Image

Image.MAX_IMAGE_PIXELS = None


def safe_name(value: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "_", value).strip(" .") or "layer"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def input_inventory(root, mapping, source_hash):
    folder = root / "layers" if (root / "layers").is_dir() else root
    paths = sorted(folder.glob("*.png"))
    if not paths or mapping.get("source_sha256", "").lower() != source_hash:
        raise ValueError("Missing layers or unconfirmed source_sha256 in layer map")
    receipt_path = root / "receipt.json"
    if folder == root and root.name.lower() == "layers" and (root.parent / "receipt.json").is_file():
        raise ValueError("Pass the run root, not its layers subdirectory")
    if receipt_path.is_file():
        run = json.loads(receipt_path.read_text(encoding="utf-8-sig"))
        if (run.get("schema") != "qwen_layered_run_receipt_v1" or run.get("status") != "success"
                or run.get("source_sha256") != source_hash or not run.get("run_id")
                or run["run_id"] != mapping.get("run_id")):
            raise ValueError("Unverified run or stale mapping; check the source and run_id")
        rows = [row for row in run["outputs"] if row["category"] == "layers"]
        full = [row for row in run["outputs"] if row["category"] == "full"]
        if (len(paths) != run["parameters"]["layers"] or len(rows) != len(paths)
                or len(full) != 1 or len(run["outputs"]) != len(rows) + 1
                or any(row["node"] != "18" for row in rows) or full[0]["node"] != "21"):
            raise ValueError("Run layer count changed")
        reference = root / "full" / Path(full[0]["path"]).name
        if set((root / "full").glob("*.png")) != {reference} or digest(reference) != full[0]["sha256"]:
            raise ValueError("Regenerated reference missing or changed")
        expected = {Path(row["path"]).name: row["sha256"] for row in rows}
    else:
        # Legacy or manual sources require an independently frozen file list.
        if mapping.get("run_id") or (root / "request.json").exists():
            raise ValueError("Run receipt missing; do not reinterpret an incomplete run as manual input")
        expected = mapping.get("input_sha256", {})
    if not isinstance(expected, dict) or set(expected) != {p.name for p in paths}:
        raise ValueError("Incomplete or unexpected input PNGs; compare the frozen layer inventory")
    return paths,expected


def verified_rgba(path, expected):
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=expected.lower(): raise ValueError(f"Layer content changed: {path.name}")
    im=Image.open(io.BytesIO(raw))
    if im.format!="PNG" or im.mode!="RGBA":
        im.close()
        raise ValueError(f"Expected RGBA PNG: {path.name}")
    return im


def main() -> int:
    parser = argparse.ArgumentParser(description="Restore Qwen RGBA layers to the original canvas size.")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--layers-dir", type=Path, required=True)
    parser.add_argument("--mapping", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    source_path = args.source.resolve()
    mapping = json.loads(args.mapping.read_text(encoding="utf-8-sig"))
    if mapping.get("schema") != "photoshop_ai_layer_map_v1":
        raise RuntimeError("Unexpected layer map schema")
    source_hash = str(mapping.get("source_sha256","")).lower()
    if not re.fullmatch("[0-9a-f]{64}",source_hash):raise ValueError("Missing source SHA-256")
    layer_paths,expected = input_inventory(args.layers_dir,mapping,source_hash)
    if not mapping.get("layers"):
        raise ValueError("No selected layers")
    selected, names = {}, set()
    for item in mapping["layers"]:
        idx, name = item["index"], item["name"].strip().casefold()
        if type(idx) is not int or not 1 <= idx <= len(layer_paths) or idx in selected:
            raise ValueError(f"Invalid or repeated layer index {idx}")
        if not name or name in names or item["mode"] not in ("original_rgb_masked", "ai_rgba"):
            raise ValueError(f"Invalid layer name or mode: {item}")
        if item["mode"] == "ai_rgba" and item.get("ai_inferred", True) is not True:
            raise ValueError("Generated pixels must be identified as inferred")
        selected[idx] = item
        names.add(name)
    with source_path.open("rb") as stream:
        if hashlib.file_digest(stream,"sha256").hexdigest()!=source_hash: raise ValueError("Source changed before restoration")
        stream.seek(0)
        opened=Image.open(stream)
        source = opened.convert("RGB") if any(x["mode"] == "original_rgb_masked" for x in mapping["layers"]) else None
        size = opened.size
        dpi = opened.info.get("dpi")
        icc = opened.info.get("icc_profile")
        opened.close()
    args.output_dir.mkdir(parents=True,exist_ok=False)
    canvas=None
    outputs={}
    for index,path in enumerate(layer_paths,1):
        with verified_rgba(path,expected[path.name]) as opened:
            canvas=canvas or opened.size
            if opened.size!=canvas: raise ValueError(f"Layer canvas changed: {path.name}")
            if index not in selected:
                opened.verify()
                continue
            item=selected[index]
            if item["mode"] == "original_rgb_masked":
                mask=opened.getchannel("A")
                if mask.size!=size: mask=mask.resize(size,Image.Resampling.LANCZOS)
                result=source.convert("RGBA")
                result.putalpha(mask)
                mask.close()
            else:
                result=opened.copy() if opened.size==size else opened.resize(size,Image.Resampling.LANCZOS)
        output = args.output_dir / f"{index:03d}_{safe_name(item['name'])}.png"
        save_args = {}
        if dpi: save_args["dpi"] = dpi
        if icc: save_args["icc_profile"] = icc
        with output.open("xb") as stream:
            result.save(stream, format="PNG", **save_args)
        result.close()
        outputs[index]={"index": index, "name": item["name"], "mode": item["mode"], "path": str(output.resolve()), "size": list(size), "bytes": output.stat().st_size, "sha256": digest(output), "ai_inferred": bool(item.get("ai_inferred", item["mode"] == "ai_rgba"))}
    if digest(source_path) != source_hash:
        raise ValueError("Source changed while restoring layers")
    receipt = {"schema": "original_size_layer_receipt_v1", "source": str(source_path), "source_sha256": source_hash,
               "run_id": mapping.get("run_id"), "canvas": list(size), "outputs": [outputs[i] for i in selected]}
    receipt_path = args.output_dir / "receipt.json"
    with receipt_path.open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, ensure_ascii=False, indent=2)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
