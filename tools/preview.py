"""Build quick-look previews for one source stored in the releases.

Samples assets evenly from the stored zips and makes:
  * models (glb/gltf/fbx/obj): a contact sheet of Blender renders        -> preview-<source>.png
  * audio: a contact sheet of spectrograms with durations + 4 s clips     -> preview-<source>.png, clips-<source>.zip
  * images (textures): a contact sheet of thumbnails                      -> preview-<source>.png
and uploads them to the repo's "previews" release. Nothing here changes the stored assets.

    python tools/preview.py --repo owner/name --source kenney-vehicles --max 24
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

MODEL_EXT = (".glb", ".gltf", ".fbx", ".obj")
AUDIO_EXT = (".wav", ".ogg", ".mp3", ".flac")
IMAGE_EXT = (".jpg", ".jpeg", ".png")
MAX_PART_BYTES = int(1.6 * 1024**3)


def pick_evenly(items: list[str], n: int) -> list[str]:
    """Return up to n items spread across the whole sorted list (not just the first n)."""
    items = sorted(items)
    if n <= 0 or len(items) <= n:
        return items
    step = len(items) / n
    return [items[int(i * step)] for i in range(n)]


def classify(names: list[str]) -> tuple[str, list[str]]:
    """Decide what kind of source this is from the file names. Returns (kind, candidate names)."""
    low = [(n, n.lower()) for n in names if not n.endswith("/")]
    for kind, exts in (("models", MODEL_EXT), ("audio", AUDIO_EXT), ("images", IMAGE_EXT)):
        hits = [n for n, l in low if l.endswith(exts)]
        if hits:
            if kind == "images":  # prefer colour maps over normal/roughness/etc. when the set has them
                colour = [n for n in hits if re.search(r"(color|colour|albedo|diff|basecolor)", n.lower())]
                hits = colour or hits
            if kind == "models":  # a glTF's textures are not models; keep one entry per model file
                glb = [n for n in hits if n.lower().endswith(".glb")]
                hits = glb or hits
            return kind, hits
    return "none", []


def sh(*args: str, check: bool = True, capture: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(args, check=check, text=True, capture_output=capture)


def find_manifest(repo: str, source: str, work: Path) -> dict:
    tags = sh("gh", "api", f"repos/{repo}/releases", "--paginate", "-q", ".[].tag_name", capture=True).stdout.split()
    for tag in tags:
        if not tag.startswith("assets-"):
            continue
        res = sh("gh", "release", "download", tag, "-R", repo, "-p", f"{source}.manifest.json",
                 "-D", str(work), "--clobber", check=False, capture=True)
        path = work / f"{source}.manifest.json"
        if res.returncode == 0 and path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            data["_tag"] = tag
            return data
    raise SystemExit(f"{source}: no manifest found in any assets-* release (not downloaded yet?)")


def download_parts(repo: str, manifest: dict, work: Path, limit: int = 2) -> list[Path]:
    got: list[Path] = []
    for part in manifest.get("parts", [])[:limit]:
        if part.get("bytes", 0) > MAX_PART_BYTES:
            print(f"skip oversized part {part['name']}")
            continue
        sh("gh", "release", "download", manifest["_tag"], "-R", repo, "-p", part["name"], "-D", str(work), "--clobber")
        got.append(work / part["name"])
    return got


def members_for(z: zipfile.ZipFile, name: str) -> list[str]:
    """A .gltf needs its sibling .bin and textures; a .glb is self-contained."""
    if name.lower().endswith(".gltf"):
        prefix = name.rsplit("/", 1)[0] + "/" if "/" in name else ""
        return [m for m in z.namelist() if m.startswith(prefix) and not m.endswith("/")]
    return [name]


def extract(z: zipfile.ZipFile, names: list[str], dest: Path) -> list[Path]:
    out = []
    for name in names:
        for m in members_for(z, name):
            target = dest / m
            if not str(target.resolve()).startswith(str(dest.resolve())):
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(m) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
        out.append(dest / name)
    return out


def caption(path: Path, extra: str = "") -> str:
    base = path.stem if len(path.stem) <= 30 else path.stem[:27] + "..."
    return f"{base} {extra}".strip()


def make_sheet(cells: list[tuple[Path, str]], cell_w: int, cell_h: int, cols: int, out: Path) -> None:
    from PIL import Image, ImageDraw
    rows = (len(cells) + cols - 1) // cols
    cap_h = 30
    sheet = Image.new("RGB", (cols * cell_w, rows * (cell_h + cap_h)), (24, 24, 28))
    draw = ImageDraw.Draw(sheet)
    for i, (img_path, text) in enumerate(cells):
        x, y = (i % cols) * cell_w, (i // cols) * (cell_h + cap_h)
        try:
            im = Image.open(img_path).convert("RGB")
            im.thumbnail((cell_w, cell_h))
            sheet.paste(im, (x + (cell_w - im.width) // 2, y + (cell_h - im.height) // 2))
        except Exception:  # noqa: BLE001 - leave an empty cell
            draw.text((x + 8, y + cell_h // 2), "no preview", fill=(160, 160, 160))
        draw.text((x + 6, y + cell_h + 6), text, fill=(230, 230, 230))
    sheet.save(out, optimize=True)


def preview_models(files: list[Path], work: Path, out: Path) -> int:
    jobs = [{"path": str(f), "out": str(work / f"r{i:03d}.png")} for i, f in enumerate(files)]
    (work / "jobs.json").write_text(json.dumps(jobs))
    try:  # a model that hangs Blender must not stall the whole job; keep whatever rendered so far
        subprocess.run(["blender", "-b", "-P", str(Path(__file__).with_name("blender_render.py")), "--",
                        str(work / "jobs.json")], check=False, text=True, timeout=20 * 60)
    except subprocess.TimeoutExpired:
        print("Blender timed out; using the renders finished so far")
    cells = [(Path(j["out"]), caption(f)) for j, f in zip(jobs, files) if Path(j["out"]).exists()]
    if cells:
        make_sheet(cells, 320, 320, 6, out)
    return len(cells)


def duration(path: Path) -> float:
    res = sh("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path), check=False, capture=True)
    try:
        return float(res.stdout.strip())
    except ValueError:
        return 0.0


def preview_audio(files: list[Path], work: Path, out: Path, clips_zip: Path) -> int:
    cells = []
    clips = work / "clips"
    clips.mkdir()
    for i, f in enumerate(files):
        png = work / f"s{i:03d}.png"
        res = sh("ffmpeg", "-y", "-v", "error", "-i", str(f), "-lavfi", "showspectrumpic=s=320x110:legend=0:scale=log",
                 str(png), check=False, capture=True)
        if res.returncode != 0 or not png.exists():
            continue
        dur = duration(f)
        cells.append((png, caption(f, f"{dur:.1f}s")))
        sh("ffmpeg", "-y", "-v", "error", "-i", str(f), "-t", "4", "-ac", "1", "-b:a", "64k",
           str(clips / f"{i:03d}-{f.stem[:40]}.mp3"), check=False, capture=True)
    if cells:
        make_sheet(cells, 320, 110, 4, out)
        with zipfile.ZipFile(clips_zip, "w", zipfile.ZIP_DEFLATED) as z:
            for c in sorted(clips.glob("*.mp3")):
                z.write(c, c.name)
    return len(cells)


def preview_images(files: list[Path], out: Path) -> int:
    cells = [(f, caption(f)) for f in files]
    make_sheet(cells, 256, 256, 6, out)
    return len(cells)


def upload(repo: str, files: list[Path]) -> None:
    if sh("gh", "release", "view", "previews", "-R", repo, check=False, capture=True).returncode != 0:
        # Parallel jobs can race to create it; whoever loses just uploads into the winner's release.
        sh("gh", "release", "create", "previews", "-R", repo, "--title", "Previews",
           "--notes", "Quick-look contact sheets of stored assets. Regenerated by the Previews workflow.",
           check=False, capture=True)
    sh("gh", "release", "upload", "previews", "-R", repo, "--clobber", *[str(f) for f in files])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--max", type=int, default=24)
    ap.add_argument("--no-upload", action="store_true")
    ap.add_argument("--out", default="previews-out")
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        manifest = find_manifest(args.repo, args.source, work)
        parts = download_parts(args.repo, manifest, work)
        if not parts:
            raise SystemExit(f"{args.source}: nothing downloadable")

        names: list[str] = []
        zips = {}
        for p in parts:
            z = zipfile.ZipFile(p)
            zips[p] = z
            names += [f"{p.name}::{n}" for n in z.namelist() if not n.endswith("/")]
        kind, hits = classify([n.split("::", 1)[1] for n in names])
        by_name = {}
        for n in names:
            part, member = n.split("::", 1)
            by_name.setdefault(member, part)
        chosen = pick_evenly([h for h in hits if h in by_name], args.max)
        print(f"{args.source}: kind={kind}, candidates={len(hits)}, sampling {len(chosen)}")
        if kind == "none":
            print("no previewable files")
            return 0

        dest = work / "x"
        dest.mkdir()
        files: list[Path] = []
        for name in chosen:
            z = next(zz for p, zz in zips.items() if p.name == by_name[name])
            files += extract(z, [name], dest)

        sheet = out_dir / f"preview-{args.source}.png"
        outputs = [sheet]
        if kind == "models":
            n = preview_models(files, work, sheet)
        elif kind == "audio":
            clips = out_dir / f"clips-{args.source}.zip"
            n = preview_audio(files, work, sheet, clips)
            outputs.append(clips)
        else:
            n = preview_images(files, sheet)
        print(f"{args.source}: {n} previews")
        if n == 0:
            # e.g. animation packs that hold only a skeleton and clips, no mesh to draw
            print(f"{args.source}: nothing drawable (no meshes / unreadable files)")
            return 0
        outputs = [o for o in outputs if o.exists()]
        if not args.no_upload:
            upload(args.repo, outputs)
            url = f"https://github.com/{args.repo}/releases/tag/previews"
            summary = os.environ.get("GITHUB_STEP_SUMMARY")
            if summary:
                with open(summary, "a", encoding="utf-8") as fh:
                    fh.write(f"### {args.source}: {n} {kind} previews\n\n[Open the previews release]({url})\n\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
