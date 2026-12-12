"""Download the free CC0 textures and sky for the Glitch City test game from Poly Haven.

Poly Haven assets are CC0 (public domain): free for any use, no attribution required (we credit them anyway).
Run once on the machine that opens the Unity project:

    python scripts/fetch_city_assets.py            # 1K textures, about 25 MB
    python scripts/fetch_city_assets.py --res 2k   # sharper, about 4x larger

Files land in unity3d/Assets/City/Textures as <slot>_diff.jpg, <slot>_nor.jpg and sky.hdr; Unity's editor setup
(Assets/City/Editor/CitySetup.cs) turns them into materials. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

API = "https://api.polyhaven.com"
HEADERS = {"User-Agent": "ai-playtester-asset-fetch/0.1"}
OUT = Path(__file__).resolve().parents[1] / "unity3d" / "Assets" / "City" / "Textures"

# slot -> (preferred Poly Haven ids, fallback pattern over all texture ids)
SLOTS: dict[str, tuple[list[str], str]] = {
    "asphalt": (["asphalt_02", "asphalt_track", "aerial_asphalt_01"], r"asphalt"),
    "cobble": (["cobblestone_floor_001", "cobblestone_floor_01", "cobblestone_square_01"], r"cobble"),
    "grass": (["aerial_grass_rock", "grass_path_2", "forrest_ground_01"], r"grass"),
    "pavement": (["patterned_paving", "paving_stones", "concrete_pavers"], r"paving|pavement|pavers"),
    "brick": (["red_brick_03", "red_brick", "brick_wall_001", "brick_wall_02"], r"brick"),
    "plaster": (["painted_plaster_wall", "beige_wall_001", "plastered_wall"], r"plaster"),
    "concrete": (["concrete_wall_008", "concrete_wall_004", "concrete_floor_02"], r"concrete"),
    "metal": (["corrugated_iron", "corrugated_iron_02", "metal_plate"], r"corrugated|metal_plate"),
    "wood": (["wood_planks", "wood_planks_grey", "plank_flooring"], r"plank"),
    "bark": (["bark_willow", "pine_bark", "bark_brown_01"], r"bark"),
    "leaves": (["forest_leaves_02", "forest_leaves_03"], r"leaves"),
}
SKY = ["kloofendal_48d_partly_cloudy_puresky", "kloofendal_43d_clear_puresky", "qwantani_puresky"]


def get_json(url: str):
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=60) as r:
        return json.load(r)


def download(url: str, dest: Path) -> None:
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=300) as r:
        dest.write_bytes(r.read())
    print(f"  {dest.name}  {dest.stat().st_size // 1024} KB")


def pick(assets: dict, preferred: list[str], pattern: str | None = None, category: str | None = None) -> str | None:
    for asset_id in preferred:
        if asset_id in assets:
            return asset_id
    ranked = sorted(assets.items(), key=lambda kv: -kv[1].get("download_count", 0))
    for asset_id, info in ranked:
        if (pattern and re.search(pattern, asset_id)) or (category and category in info.get("categories", [])):
            return asset_id
    return None


def url_of(files: dict, key: str, res: str, fmt: str) -> str | None:
    by_res = files.get(key) or {}
    for r in (res, "1k", "2k"):
        entry = (by_res.get(r) or {}).get(fmt)
        if entry and entry.get("url"):
            return entry["url"]
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--res", default="1k", choices=["1k", "2k", "4k"])
    ap.add_argument("--force", action="store_true", help="download again even if the file exists")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    credits = ["# Texture credits", "", "All from [Poly Haven](https://polyhaven.com), CC0 (public domain).", ""]

    textures = get_json(f"{API}/assets?t=textures")
    for slot, (preferred, pattern) in SLOTS.items():
        asset_id = pick(textures, preferred, pattern)
        if not asset_id:
            print(f"! no texture found for {slot}; the game will use a plain colour")
            continue
        print(f"{slot}: {asset_id}")
        files = get_json(f"{API}/files/{asset_id}")
        for key, suffix in (("Diffuse", "diff"), ("nor_gl", "nor")):
            dest = OUT / f"{slot}_{suffix}.jpg"
            url = url_of(files, key, a.res, "jpg")
            if url and (a.force or not dest.exists()):
                download(url, dest)
        credits.append(f"- {slot}: [{textures[asset_id].get('name', asset_id)}](https://polyhaven.com/a/{asset_id})")

    hdris = get_json(f"{API}/assets?t=hdris")
    sky_id = pick(hdris, SKY, category="skies")
    if sky_id:
        print(f"sky: {sky_id}")
        dest = OUT / "sky.hdr"
        url = url_of(get_json(f"{API}/files/{sky_id}"), "hdri", "2k" if a.res == "1k" else a.res, "hdr")
        if url and (a.force or not dest.exists()):
            download(url, dest)
        credits.append(f"- sky: [{hdris[sky_id].get('name', sky_id)}](https://polyhaven.com/a/{sky_id})")

    (OUT / "CREDITS.md").write_text("\n".join(credits) + "\n")
    print(f"done: {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
