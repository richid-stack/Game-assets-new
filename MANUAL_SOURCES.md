# Sources that need a human

These came from your list but cannot be fetched by a workflow honestly: they need a login, an email
form, a licence click, or have no public download link. Download them yourself, then push them into the
library with `python fetch_assets.py add ...` (see README) so they get a manifest entry and show up in `CATALOG.md`.

## Combat animation: the weakest part of any free pipeline

| Source | Why it's manual | What to take |
|---|---|---|
| **Mixamo** | Adobe login, no public API; check Adobe's current terms | Download as FBX with skin; punches, kicks, hit reactions, deaths, rifle/pistol sets, walk/run/crouch |
| **Rokoko free mocap** (13 fight animations, 263 assets) | Email sign-up form; link is a Google Drive folder. Page says use in games incl. commercial is fine; says nothing on redistribution | FBX, Mixamo skeleton, 30 FPS. Keep it in a **private** repo |
| **ActorCore (Reallusion)** | Account, mostly paid, per-asset licence | Free samples only; check each licence |
| **Quaternius Universal Animation Library** (CC0) | Hosted on itch/Drive links that change | Godot-ready melee/ranged/locomotion sets |
| **Cascadeur** | A tool, not a download. Use it to create the transitions and reactions the free packs lack | n/a |

Your own note applies here: collect **reactions, knockdowns, recoveries and transitions**, not just attacks.

## Kenney packs (CC0): mostly automated now

kenney.nl's `robots.txt` does not allow automated fetching of its own pages, and the fetcher honours robots.txt on
purpose, so nothing is scraped from kenney.nl. Instead the `kenney-*` sources read Kenney's original, unmodified
packs (each with Kenney's own CC0 `License.txt`) from the community mirror `github.com/ETdoFresh/kenney.nl`.
It is a third-party, single-commit mirror, so the commit hash is recorded in each manifest; to be safe, spot-check
the pack's `License.txt` against kenney.nl.

Not in the mirror, so still manual (all CC0, from kenney.nl): `blaster-kit` (the weapons source uses Kenney's
Weapon Pack instead), `city-kit-suburban`, `city-kit-commercial`, `city-kit-industrial`, `city-kit-roads`
(the road models come from the 3D road pack) and `sci-fi-sounds`. Push them in with `python fetch_assets.py add ...`.

## Characters, faces, hair, clothing

| Source | Notes |
|---|---|
| **MPFB (Blender)** | Install inside Blender: Preferences → Get Extensions → "MPFB". Then use the asset packs the workflow fetched (`makehuman-*`) via MPFB's asset library settings. |
| **Daz 3D** | Free figures exist, but the licence for game/engine use is restrictive (interactive licence needed). Verify before use. |
| **CGTrader / TurboSquid / Fab** | Per-listing licences, logins, some paid. Hand-pick; never bulk. |
| **Sketchfab** characters | Not in the default `sources.yml`: realistic human models there vary wildly in rights. Add a `sketchfab` search yourself and review `CREDITS.md`. |

## Weapons, vehicles, buildings

| Source | Notes |
|---|---|
| **Quaternius** | CC0 stylised packs (guns, vehicles, buildings); links go to Drive/itch. Placeholder-grade. |
| **BlenderKit** | Needs the add-on + account; free assets have mixed licences. Use inside Blender. |
| **Sketchfab / CGTrader gun packs** | Automated only for Sketchfab CC0/CC-BY via `sketchfab-weapons` (needs token). |

## Audio

| Source | Notes |
|---|---|
| **Sonniss GameAudioGDC** | Yearly multi-GB bundles on Sonniss's site; no stable direct link. Download, then `add --category audio --license "Sonniss GameAudioGDC licence" --accept-license`. |
| **Freesound** (WAV originals) | OAuth login. The workflow stores 192 kbps OGG previews; fetch originals by hand where quality matters. |
| **OpenGameArt**, **Pixabay SFX** | Per-asset pages, no API for audio. |
| **Boom Library / Sonniss paid libraries** | Commercial. Buy, don't scrape. |

## Tools

- **Blender**, **GIMP**, **Krita**: install from their official sites; they are not GitHub release downloads.
- **Godot Jolt** extension: Godot 4.4+ ships Jolt as a built-in physics option, so the extension is only for older Godot versions.
- **MPFB**: see above.
