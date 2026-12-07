#!/usr/bin/env bash
# Fetches the character model and animations the game uses into game/models/:
#   - Microsoft Rocketbox Pilot_Male_01 and the launch-day crew (pilots, medical, construction) (MIT)
#   - Quaternius Universal Animation Library 1 and 2 (CC0)
#   - one Poly Haven sky photograph for the prologue (CC0)
# They come from this repo's small "game-models" release (made by the "Stage game models" workflow).
# Not committed to git; the Build game (Windows) workflow runs this too.
#
# MODELS_ZIP=/path/to/game-models.zip  use a copy you already downloaded
set -euo pipefail
cd "$(dirname "$0")"

REPO="${ASSETS_REPO:-${GITHUB_REPOSITORY:-richid-stack/Game-assets-new}}"
URL="https://github.com/${REPO}/releases/download/game-models/game-models.zip"

if [ -f models/pilot_m/Export/Pilot_Male_01.fbx ] && [ -f models/crew/Pilot_Female_01/Export/Pilot_Female_01.fbx ] \
   && [ -f models/ual/UAL1.glb ] && [ -f models/ual/UAL2.glb ] && [ -f models/sky/kloppenheim_06_puresky_2k.hdr ]; then
  echo "Models already present."
  exit 0
fi

if [ -n "${MODELS_ZIP:-}" ]; then
  zip="$MODELS_ZIP"
else
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  echo "Downloading game models (about 35 MB)..."
  curl -fL --retry 3 -o "$tmp/m.zip" "$URL"
  zip="$tmp/m.zip"
fi
unzip -q -o "$zip" -d .
echo "Models ready:"
find models -type f | sort
