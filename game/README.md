# Universe game (working title)

Survival + story game set in a photoreal universe. Godot 4.7 (Forward+) for the game,
Blender (Cycles) for trailers and baked assets. Windows is the target.

`main.gd` is a test scene (alien dusk, gas giant in the sky) that proves the lighting stack works.
Ground, boulders and cliffs use real CC0 Poly Haven PBR textures. `fetch_textures.sh` downloads them
from the `assets-materials` release into `game/textures/` (run it once before opening the project in
the Godot editor; the Windows build workflow does it for you). The sky and the rock shapes are still
made in code. HDRIs and models are in this repo's `assets-*` releases (see `CATALOG.md` in the
`assets-index` release).

## The prologue: Earth, Pad 3, dawn

The game now opens on Earth (`prologue.gd`, about three minutes). You walk the last 180 m of the road to the vehicle with
the crew: ABARA and HOLLIS by the transport van, MENDES and OBI at the gate house, pad lead NAIR and Commander LINDQVIST at the
foot of the tower. At 05:57 the commander names the ship and a painter on a mast lift stencils MERIDIAN down the hull (you
see it again from the lift). Press **E** at the lift, ride up with the commander and the doctor, and **E** again at the hatch.
Then chapter two begins (below), and after it the Tessera-4 slice.
**Enter** skips the prologue. The crew are Rocketbox avatars wearing name tapes (`crew.gd`, `nametape.gd`); the pad, tower and
vehicle are primitive stand-ins built in code with Poly Haven concrete and asphalt. The sky is a real photograph (a Poly Haven
HDRI, CC0, staged into `models/sky/` by the "Stage game models" workflow; without it, or in headless runs, a procedural sky is used);
its sun is turned to match the sun light. The names and the dialogue are provisional.
Chapter three (the descent to the surface) is not built yet.

## Chapter two: the launch (`launch.gd`, about four minutes)

The hatch closes and you are in the capsule at the top of the vehicle: six couches in a ring, everyone lying on their back with their
heads toward the middle (you, and the five crew, the same Rocketbox avatars seated and tipped over). The cabin is built in code (the
inside of a truncated cone, lockers, a ring of flight-data screens that show the live clock, altitude, speed and g, a hatch window and
two side windows). You can turn your head with the mouse (slower the more g you pull); you cannot get up.
The ride is five short scenes with a grey-out between them (countdown, ignition and liftoff, max-Q, booster separation, the last burn and
main engine cutoff), then the long cruise as six title cards (ship clock and home clock drifting apart) ending with the beacon's carrier
tone, and the Tessera-4 slice begins. Everything that changes (g, shake, sky, sun, sound, screens) is a function of the mission clock.
The sky fades from the dawn photograph to stars, the Earth (procedural, not a photograph yet) appears at cutoff, and a pen and E.'s
photograph float free when the engines stop. The sound is synthesised too (`tools/make_sounds.py`: engine roar, ignition, separation
bangs, cabin hum, creaks, radio squelch, the beacon's tone). The dialogue is provisional. **Enter** skips it.

Shots: `--shot=launch_cabin|launch_up|launch_look|launch_ignite|launch_maxq|launch_sep|launch_g|launch_zero|launch_earth|launch_cmd|launch_card`.

## Voices

Every line of dialogue is spoken, not just subtitled: the crew, the ground staff, LAUNCH CONTROL (through a radio filter,
one number per second for the countdowns) and Voss's recorder logs. The voices are generated, one per character, with
Kokoro-82M (Apache-2.0) and `kokoro-onnx` (MIT): `tools/make_voices.py` reads the dialogue out of the scripts
(`tools/voice_lines.py` finds it), speaks it, and writes `audio/voice/*.ogg` and `voice_index.gd` (each line's length and a
mouth-movement envelope). The cast is the `CAST` table at the top of `make_voices.py`; change a voice there and run it again.

    pip install kokoro-onnx soundfile numpy        # and ffmpeg
    # kokoro-v1.0.onnx and voices-v1.0.bin: https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0
    python3 tools/make_voices.py --model kokoro-v1.0.onnx --voices voices-v1.0.bin --report

A file is found by speaker plus the md5 of the words (`voice.gd`), so editing a line leaves it silent (the subtitle still
shows) until the tool is run again; `tests/test_voice_lines.py` fails until it has been. In the game the voice of someone
in the scene comes from their head (3D), Voss's recorder and the radio are flat, the world's loops duck while somebody
speaks, the capsule adds a little room reverb, and the speaker's jaw follows the voice (the avatars have jaw and eyelid bones;
they also blink). `--shot=pad_face` with `--mouth-test` or `--blink-test` renders a face close-up to check them.
Not yet heard on real speakers, and the voices are a text-to-speech stand-in for real actors.

## Playing the slice (Tessera-4)

You are J. Voss, engineer on the relief ship MERIDIAN, sent after the first expedition (HALCYON) went silent.
The Left are that crew. Walk to the supply cache, hold **E** to refill your suit air, then reach the beacon before you run out.
The Left walk this planet. They hear you before they see you.

The story is told by a title card, the suit recorder (each log is stamped with the mission clock) and what you find: the
cache tally, a name tape on one of the Left, a beacon that calls MERIDIAN by a name chosen after it was sent.
The time cost is the transit: the ship clock and the home clock differ by years (they are shown on the title card and the end card only).
The names (J. Voss, E. Voss, Meridian, Halcyon) are provisional and live in `planets.gd`, with all the log text.

**WASD** move, **Shift** sprint (costs more air and is loud), **Space** jump, **mouse** look,
**left click** fire, **R** reload (and restart after you die or win).

- You have a pistol: 12 in the magazine, 12 spare, and 12 more at the cache. Ammunition is scarce on purpose.
- A shot carries a long way. A walking player is heard from about 9 m, a sprinting one from about 26 m.
- A headshot kills in one shot, a body shot takes about four. You cannot fire while sprinting.
- A bite tears your suit. The suit leaks air faster the worse it is torn, and you die when it is gone. The cache patches it slowly.
- Some of the Left lie on the ground until you get close, shoot near them, or start refilling at the cache.

`planets.gd` holds the per-planet data (Tessera-4 is "zombies": the Left), including where they stand.

Test switches, after `--` on the command line:
- `--bot` : a bot plays the whole slice, shoots what attacks it, and prints what happened and which story logs fired (run with `--headless --fixed-fps 60`)
- `--no-enemies` : the same without the Left (to test the route alone)
- `--prologue` : with `--bot`, the bot plays Earth first (lift, hatch) and then the slice; `--skip-prologue` starts on Tessera-4 (the bot and the planet `--shot`s do that by default)
- `--film` : a scripted walk through the whole prologue (the bot looks at the crew, the hull and the sky, waits for each line, then boards); meant for `--write-movie`, e.g. `godot --path game --write-movie out.avi --fixed-fps 24 -- --film`. It quits by itself at the end card
- `--shot=pad_start|pad_van|pad_gate|pad_naming|pad_base|pad_crew|pad_crew2|pad_tape|pad_rocket|pad_lift|pad_ride|pad_top|pad_hatch|pad_sky|pad_card` : the same for the pad
- `--shot=start|intro|cache|lowair|patch|patch_close|beacon|end|dead|pistol|fire|hurt|lying|zombie|zombie_run|zombie_bite|zombie_die|zombie_rise` : puts the player in a spot, for screenshots

## Models, sound, and the private build

- `fetch_models.sh` downloads the Rocketbox pilot and the eight launch-day crew (MIT; crew textures shrunk to 1024 px by
  `tools/shrink_crew_textures.py`) and the Quaternius animations (CC0) from the `game-models` release into
  `game/models/`. The **Stage game models** workflow makes that release. The animations are moved onto each avatar's skeleton at
  load time by `retarget.gd`.
- All sound in this repo is synthesised by `tools/make_sounds.py` (numpy, scipy, ffmpeg) into `game/audio/`, so it can be shared.
  `audio.gd` plays a sound "slot" from `res://private/audio/` first and from `res://audio/` otherwise.
- `game/private/` is ignored by git and the public build refuses to run if anything in it is tracked. The private repo
  (Game-Asset) builds the game with real recordings and a detailed pistol model dropped in there, and keeps that build in its own
  private release. Never publish such a build from this repo.
- First-person arms: `humanview.gd` puts a real human (a Mixamo character playing a Mixamo "aiming" clip, so the hand shape,
  breathing and shoulders are a person's) at the camera's eyes with the head hidden, and `arm_ik.gd` reaches both arms onto the
  pistol with a two-bone solve after the animation runs. The right hand's grip offset on the pistol is `grip_pos` in
  `humanview.gd`. The character and clip are Mixamo files, so they exist only in the private build (`game/private/humans`,
  `game/private/anims`); the public build keeps the plain stand-in hand, chosen in `weapon.gd`.

## Licences and the public repo

This repo is public. Builds in its releases may only contain CC0 / MIT content (Poly Haven, Quaternius,
Rocketbox, Kenney; the voices are generated with Kokoro-82M, Apache-2.0). Assets from the private Game-Asset repo (Sketchfab, Freesound) must not be put into
anything published here. A build that uses them has to be made and released inside the private repo.

## New workflows (all manual: Actions tab -> pick one -> Run workflow)

| Workflow | What it does | Output |
|---|---|---|
| **Stage game models** | Cuts the pilot model and the animations out of the big asset releases into one small release | release `game-models` |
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
