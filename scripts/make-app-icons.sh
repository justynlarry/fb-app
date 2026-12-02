#!/bin/sh
# Make the home-screen app icons (web manifest + Apple touch icon) from the play-card art.
# Same square crop as the header icon (lokis-toboggan-icon.webp: 520x520 at 470,700).
#   icon-192.png, icon-512.png   plain icons ("any")
#   icon-maskable-512.png        art at 80% on the header colour, so Android's circle/squircle mask never cuts it
#   apple-touch-icon.png         180x180 (iOS ignores WebP touch icons)
# Needs ImageMagick 7. Run from anywhere: scripts/make-app-icons.sh
# After regenerating, bump the ?v= on the icon URLs (base.html, manifest.webmanifest).
set -eu
IMG_DIR="$(cd "$(dirname "$0")/../cfb/web/static/img" && pwd)"
SRC="$IMG_DIR/lokis_toboggan_play_card.webp"
CROP="520x520+470+700"
BG="#1a1d23"   # --header-bg (light theme)

magick "$SRC" -crop "$CROP" +repage -resize 192x192 -strip "$IMG_DIR/icon-192.png"
magick "$SRC" -crop "$CROP" +repage -resize 512x512 -strip "$IMG_DIR/icon-512.png"
magick "$SRC" -crop "$CROP" +repage -resize 180x180 -strip "$IMG_DIR/apple-touch-icon.png"
magick "$SRC" -crop "$CROP" +repage -resize 410x410 -background "$BG" -gravity center -extent 512x512 \
  -strip "$IMG_DIR/icon-maskable-512.png"
for f in icon-192 icon-512 icon-maskable-512 apple-touch-icon; do
  echo "$(magick identify -format '%wx%h' "$IMG_DIR/$f.png")  $(stat -c %s "$IMG_DIR/$f.png") bytes  $f.png"
done
