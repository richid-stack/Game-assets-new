#!/usr/bin/env bash
# Fetches the CC0 PBR texture sets the game uses (Poly Haven, 2K) from this repo's
# "assets-materials" release into game/textures/. Run it before opening or exporting the project.
# The textures are not committed to git; the Build game (Windows) workflow runs this too.
#
# PH_ZIP=/path/to/polyhaven-textures.part-001.zip  use a copy you already downloaded
set -euo pipefail
cd "$(dirname "$0")"

REPO="${ASSETS_REPO:-${GITHUB_REPOSITORY:-richid-stack/Game-assets-new}}"
URL="https://github.com/${REPO}/releases/download/assets-materials/polyhaven-textures.part-001.zip"
SETS=(rocky_terrain_02 rock_boulder_dry rock_face_03 metal_plate rusty_metal_02 concrete_floor_02 concrete_floor_worn_001 asphalt_02)

missing=0
for s in "${SETS[@]}"; do
  [ -f "textures/$s/${s}_Diffuse_2k.jpg" ] || missing=1
done
if [ "$missing" = 0 ]; then
  echo "Textures already present."
  exit 0
fi

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

if [ -n "${PH_ZIP:-}" ]; then
  zip="$PH_ZIP"
else
  echo "Downloading Poly Haven textures (about 700 MB)..."
  curl -fL --retry 3 -o "$tmp/ph.zip" "$URL"
  zip="$tmp/ph.zip"
fi

for s in "${SETS[@]}"; do
  mkdir -p "textures/$s"
  unzip -q -o -j "$zip" "materials/polyhaven-textures/$s/*_2k.jpg" -d "textures/$s"
done
echo "Textures ready:"
ls textures
