#!/bin/sh
# Make the Scores page background (lokis-pitch-landscape.webp) from the play-card art.
# Crops to the green pitch only (no cream title header, no torn paper edges), rotates it
# to landscape, and writes a small WebP next to the source. The original is never changed.
#
# Needs ImageMagick 7 (`magick`). Run from anywhere:
#   scripts/make-pitch-bg.sh
# After regenerating, bump the ?v= on the image URL in cfb/web/static/style.css.
set -eu

IMG_DIR="$(cd "$(dirname "$0")/../cfb/web/static/img" && pwd)"
SRC="$IMG_DIR/lokis_toboggan_play_card.webp"
OUT="$IMG_DIR/lokis-pitch-landscape.webp"

# Pitch area in the 1445x2172 source, a few px inside the green so the darkened,
# torn edges don't show: width x height + left + top.
CROP="1340x1426+56+690"
# The cropped pitch is ~1426 px long once rotated; don't enlarge it ('>' = shrink only).
MAX_WIDTH=1920
QUALITY=70

magick "$SRC" -crop "$CROP" +repage -rotate 90 \
  -resize "${MAX_WIDTH}x>" -strip -quality "$QUALITY" "$OUT"

echo "input:  $(magick identify -format '%wx%h' "$SRC")  $(stat -c %s "$SRC") bytes  $SRC"
echo "output: $(magick identify -format '%wx%h' "$OUT")  $(stat -c %s "$OUT") bytes  $OUT"
size=$(stat -c %s "$OUT")
if [ "$size" -gt 153600 ]; then
  echo "warning: output is over 150 KB; lower QUALITY" >&2
fi
