# Universe game (working title)

Survival + story game set in a photoreal universe. Godot 4.7 (Forward+) for the game,
Blender (Cycles) for trailers and baked assets. Windows is the target.

`main.gd` is a test scene (alien dusk, gas giant in the sky) that proves the lighting stack works.
Ground, boulders and cliffs use real CC0 Poly Haven PBR textures. `fetch_textures.sh` downloads them
from the `assets-materials` release into `game/textures/` (run it once before opening the project in
the Godot editor; the Windows build workflow does it for you). The sky and the rock shapes are still
made in code. HDRIs and models are in this repo's `assets-*` releases (see `CATALOG.md` in the
`assets-index` release).

## New workflows (all manual: Actions tab -> pick one -> Run workflow)

| Workflow | What it does | Output |
|---|---|---|
| **Build game (Windows)** | Exports `game/` to a Windows `.exe` | release `game-builds` |
| **Blender render** | Renders `blender/planet.py` on the runner CPU (official Blender, with denoiser) | release `renders` |
| **Kaggle GPU job** | Runs `kaggle/blender-gpu` on a free Kaggle GPU and brings the result back | release `kaggle-output` |
| **Relay fetch** | Downloads one public URL on a runner and stores it in release `relay` | release `relay` |

The existing asset workflows (`fetch-assets`, `catalog`, `tests`) are not changed.

GitHub only lets you run a manual workflow once its file is on the default branch, so merge the
PR first.

## Kaggle GPU one-time setup

1. Kaggle account, phone-verified (needed for GPU and internet in notebooks).
2. Kaggle -> Settings -> API -> create a new token (a long string starting with `KGAT_`; Kaggle shows it once).
3. Repo -> Settings -> Secrets and variables -> Actions -> add `KAGGLE_API_TOKEN` (that token) and,
   to be safe, `KAGGLE_USERNAME` (your Kaggle username; the job tries to read it from the token first).

The Kaggle job has not finished a run end to end yet. Kaggle's free GPU queue can take hours. If the
workflow's wait runs out while Kaggle still has the notebook queued, run **Kaggle GPU job** again with
`mode = collect`: it starts nothing new, it just waits for the run already on Kaggle and downloads it.

## Relay fetch rules

This repo is public, so anything in a release is public. Only relay files whose licence allows
redistribution (CC0 / CC-BY, etc.). Do not relay Unity, Unreal or other account-gated downloads.
