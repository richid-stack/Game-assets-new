# Universe game (working title)

Survival + story game set in a photoreal universe. Godot 4.7 (Forward+) for the game,
Blender (Cycles) for trailers and baked assets. Windows is the target.

`main.gd` is a test scene (alien dusk, gas giant in the sky) that proves the lighting stack works.
Ground, boulders and cliffs use real CC0 Poly Haven PBR textures. `fetch_textures.sh` downloads them
from the `assets-materials` release into `game/textures/` (run it once before opening the project in
the Godot editor; the Windows build workflow does it for you). The sky and the rock shapes are still
made in code. HDRIs and models are in this repo's `assets-*` releases (see `CATALOG.md` in the
`assets-index` release).

## Playing the slice (Tessera-4)

Walk to the supply cache, hold **E** to refill your suit air, then reach the beacon before you run out.
**WASD** move, **Shift** sprint (costs more air), **Space** jump, **mouse** look, **R** restart after you die or win.
Every planet is meant to have either aliens or zombies. `planets.gd` holds the per-planet data
(Tessera-4 is "zombies": the Left). The enemies themselves are the next step.

Test switches, after `--` on the command line:
- `--bot` : a bot plays the whole slice and prints what happened (run with `--headless`)
- `--shot=start|cache|lowair|beacon|dead` : puts the player in a spot, for screenshots

## Licences and the public repo

This repo is public. Builds in its releases may only contain CC0 / MIT content (Poly Haven, Quaternius,
Rocketbox, Kenney). Assets from the private Game-Asset repo (Sketchfab, Freesound) must not be put into
anything published here. A build that uses them has to be made and released inside the private repo.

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
