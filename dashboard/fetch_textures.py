"""Downloads the hero game's CC0 textures from Poly Haven and packs them for the page.

    python dashboard/fetch_textures.py        # needs Pillow; writes dashboard/frontend/textures/

Each surface gets three 1K WebP files: <slot>_col (colour), <slot>_nor (normal) and <slot>_arm (ambient occlusion,
roughness and metalness in the red, green and blue channel). sets.json and CREDITS.md name the source of each one.
The files are committed, so this only has to run again when a texture changes.
"""
from __future__ import annotations

import io
import json
import sys
import urllib.request
from pathlib import Path

from PIL import Image, ImageStat

API = "https://api.polyhaven.com"
OUT = Path(__file__).resolve().parent / "frontend" / "textures"
SLOTS = {"soil": "brown_mud_03", "stone": "mossy_rock", "leaf": "concrete_moss", "bark": "bark_brown_02", "oak": "rough_wood", "iron": "rusty_metal_04",
         "steel": "blue_metal_plate", "paint": "green_metal_rust", "brass": "rust_coarse_01", "cloth": "rough_linen"}
QUALITY = {"col": 62, "nor": 72, "arm": 55}
FINE = {"leaf", "steel", "paint"}  # faint scratches and grain: these need, and with their small size can have, a better quality


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "ai-playtester-asset-fetch/0.1"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def picture(files: dict, key: str) -> Image.Image | None:
    entry = files.get(key, {}).get("1k", {}).get("jpg")
    return Image.open(io.BytesIO(get(entry["url"]))).convert("RGB") if entry else None


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    only, path = sys.argv[1:], OUT / "sets.json"
    sets = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    for slot, name in SLOTS.items():
        if only and slot not in only:
            continue
        files, info = json.loads(get(f"{API}/files/{name}")), json.loads(get(f"{API}/info/{name}"))
        maps = {"col": picture(files, "Diffuse"), "nor": picture(files, "nor_gl"), "arm": picture(files, "arm")}
        if maps["arm"] is None:
            grey = [(picture(files, k) or Image.new("RGB", (1024, 1024), d)).convert("L") for k, d in (("AO", "white"), ("Rough", "grey"), ("Metal", "black"))]
            maps["arm"] = Image.merge("RGB", grey)
        size = 0
        for kind, im in maps.items():
            f = OUT / f"{slot}_{kind}.webp"
            im.save(f, "WEBP", quality=90 if slot in FINE else QUALITY[kind], method=6)
            size += f.stat().st_size
        sets[slot] = {"id": name, "name": info["name"], "authors": sorted(info["authors"]), "mean": [round(v / 255, 4) for v in ImageStat.Stat(maps["col"]).mean]}
        print(f"{slot}: {info['name']} by {', '.join(info['authors'])}, {maps['col'].size[0]} px, {size // 1024} KB")
    path.write_text(json.dumps({k: sets[k] for k in SLOTS if k in sets}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    credits = [f"- {k}: [{v['name']}](https://polyhaven.com/a/{v['id']}) by {', '.join(v['authors'])}" for k, v in sets.items()]
    (OUT / "CREDITS.md").write_text("\n".join(["# Texture credits", "", "All from [Poly Haven](https://polyhaven.com), CC0 (public domain), 1K, packed as WebP by `dashboard/fetch_textures.py`.", "", *credits]) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
