#!/usr/bin/env python3
"""Shrinks the Rocketbox crew textures so the game bundle stays small.

The avatars ship 2048x2048 uncompressed TGA files (12 MB each). The game only needs colour and normal maps at
up to 1024 px: colour becomes JPEG (PNG when it carries real transparency, e.g. hair and lashes), normal becomes
PNG, and the specular maps are dropped (the game sets roughness itself).

usage: shrink_crew_textures.py <folder holding one subfolder per avatar, each with a Textures/ folder>
"""
import sys
from pathlib import Path

from PIL import Image

MAX_SIDE = 1024


def shrink(img: Image.Image) -> Image.Image:
    w, h = img.size
    scale = MAX_SIDE / max(w, h)
    if scale < 1.0:
        img = img.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)
    return img


def main(root: Path) -> None:
    n_in = n_out = 0
    for tga in sorted(root.glob("*/Textures/*.tga")):
        n_in += tga.stat().st_size
        stem = tga.stem
        if stem.endswith("_specular"):
            tga.unlink()
            continue
        img = Image.open(tga)
        img.load()
        if stem.endswith("_normal"):
            out = tga.with_suffix(".png")
            shrink(img.convert("RGB")).save(out, optimize=True)
        elif img.mode == "RGBA" and img.getchannel("A").getextrema()[0] < 250:
            out = tga.with_suffix(".png")
            shrink(img).save(out, optimize=True)
        else:
            out = tga.with_suffix(".jpg")
            shrink(img.convert("RGB")).save(out, quality=90, optimize=True)
        n_out += out.stat().st_size
        tga.unlink()
    print(f"textures: {n_in / 1e6:.0f} MB -> {n_out / 1e6:.0f} MB")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
