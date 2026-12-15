# Game assets (public, CC0 / MIT only)

Open-licensed game assets collected by GitHub Actions into **Releases** (one release per category).
This public repo only holds assets that are free to redistribute without attribution:
**CC0, public domain, or MIT** (MIT items keep their licence file).

Anything that needs credits (CC-BY), an API token (Sketchfab, Freesound) or was downloaded by hand
(Mixamo, Rokoko) belongs in a private repo, not here.

## Use it

1. **Settings → Actions → General → Workflow permissions → Read and write.**
2. **Actions → Fetch assets → Run workflow.** Leave *dry run* ticked first, then run again unticked.
   Use `categories` (e.g. `materials,environments`) to go step by step.
3. Find the files under **Releases** → `assets-<category>` (zips + a manifest per source), plus `assets-index`
   with `CATALOG.md`, `CREDITS.md` and `catalog.json`.
4. On your machine (needs the `gh` CLI): `python fetch_assets.py --repo richid-stack/Game-assets-new pull --dest library`

## Sources

| Category | Source | Notes |
|---|---|---|
| characters / clothing | MakeHuman asset packs | CC0 packs only; CC-BY packs are skipped by policy |
| characters / animation | Microsoft Rocketbox (MIT) | 115 rigged avatars + animation sets |
| weapons / vehicles / buildings / environments / audio / effects | Kenney (CC0) | **placeholder-grade** stylised kits |
| buildings / environments | fps-buildings-env-kit | compilation of CC0 Kenney/Quaternius packs; stylised |
| environments / materials | Poly Haven (HDRIs, models, textures) | realistic; see their API terms below |
| materials | ambientCG | realistic PBR, 2K |

Stylised packs are flagged `placeholder` in the catalog.

## Sketchfab hand models (private results)

**Actions → Fetch Sketchfab hand models** searches Sketchfab for hand models (CC0, CC-BY or CC-BY-SA only) and can download chosen ones.
Everything from Sketchfab goes to the private repo's branch `hand-models` (secrets `PRIVATE_REPO_TOKEN`, and `SKETCHFAB_TOKEN` for downloads;
the key is 32 characters, from Sketchfab → Settings → Password & API). Each model keeps an `ATTRIBUTION.txt`; credit the author where it is shown.
Modes: `search` (list + previews), `download` (ids you give), `both` (search, then the best few).

## Notes

- **Poly Haven**: assets are CC0, but their API terms say API use is free for non-commercial projects and commercial API
  use needs a licence. Read polyhaven.com/our-api before running those two sources for a commercial game.
- **Kenney** has no API: the fetcher reads each pack page and obeys robots.txt. If a pack's page disallows it, that
  pack is skipped with a message rather than fetched anyway.
- **MakeHuman** servers recently blocked abusive bots, so the fetcher obeys robots.txt and waits 3 s between requests.
- Everything is stored as downloaded; optimise copies for Godot separately.
- `python -m pytest -q` runs the offline tests. `MANUAL_SOURCES.md` lists sources that can't be automated.
