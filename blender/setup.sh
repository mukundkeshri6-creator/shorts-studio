#!/usr/bin/env bash
# Installs Blender 4.5 LTS + MPFB2 (MakeHuman) + the CC0 MakeHuman system assets on a GitHub Ubuntu runner.
# Downloads are cached in ~/cache between runs.
set -euo pipefail
BV=4.5
MPFB_TAG=v2.0.18
CACHE=~/cache
mkdir -p "$CACHE"

sudo apt-get update -qq
sudo apt-get install -y -qq xvfb libegl1 libgl1 libglx-mesa0 libgl1-mesa-dri libxkbcommon0 libsm6 libxi6 \
  libxrender1 libxxf86vm1 libxfixes3 libxkbcommon-x11-0 zip unzip ffmpeg >/dev/null

# --- Blender
if ! ls "$CACHE"/blender-*.tar.xz >/dev/null 2>&1; then
  ver=$(curl -fsSL "https://download.blender.org/release/Blender$BV/" | grep -o "blender-$BV\.[0-9]*-linux-x64\.tar\.xz" | sort -V | tail -1)
  echo "Downloading $ver"
  curl -fsSL -o "$CACHE/$ver" "https://download.blender.org/release/Blender$BV/$ver"
fi
mkdir -p ~/blender
tar -xJf "$(ls "$CACHE"/blender-*.tar.xz | tail -1)" -C ~/blender --strip-components=1
~/blender/blender --version | head -1

# --- MPFB2 extension (built from the tagged source)
rm -rf /tmp/mpfb2 /tmp/mpfb.zip
git clone -q --depth 1 -b "$MPFB_TAG" https://github.com/makehumancommunity/mpfb2 /tmp/mpfb2
(cd /tmp/mpfb2/src/mpfb && zip -qr /tmp/mpfb.zip .)
~/blender/blender --command extension install-file -r user_default -e /tmp/mpfb.zip

# --- MakeHuman system assets (CC0, ~267 MB)
if [ ! -f "$CACHE/mh_assets.zip" ]; then
  curl -fsSL -o "$CACHE/mh_assets.zip" \
    https://files.makehumancommunity.org/asset_packs/makehuman_system_assets/makehuman_system_assets_cc0.zip \
  || curl -fsSL -o "$CACHE/mh_assets.zip" \
    https://files2.makehumancommunity.org/asset_packs/makehuman_system_assets/makehuman_system_assets_cc0.zip
fi
DATA=$(~/blender/blender -b --python-expr \
  "import bpy,os; p=os.path.join(bpy.utils.extension_path_user('bl_ext.user_default.mpfb', create=True),'data'); os.makedirs(p,exist_ok=True); print('MPFBDATA='+p)" \
  2>/dev/null | grep '^MPFBDATA=' | cut -d= -f2-)
echo "MPFB user data: $DATA"
rm -rf /tmp/mh && mkdir -p /tmp/mh && unzip -qo "$CACHE/mh_assets.zip" -d /tmp/mh
# copy the folder that contains skins/ (the pack may have a top-level wrapper folder)
SRC=$(dirname "$(find /tmp/mh -maxdepth 3 -type d -name skins | head -1)")
cp -r "$SRC"/. "$DATA"/
ls "$DATA"
