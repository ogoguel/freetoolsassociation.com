#!/bin/sh
# Copy the MAME WebAssembly builds and ROM sets into emu/:
#   apple2gs.js/.wasm (IIGS driver) and retro.js/.wasm (Apple IIe driver, used for 5.25" Apple II software).
# These files are not in git: the wasm is ~52 MB, the ROMs are Apple's and the CFFA 2.0 card's (hard disks).
#   MAME_DIR defaults to ../mame-wasm (MAME 0.289 built with Emscripten, see claude-fta/CLAUDE.md).
set -eu
cd "$(dirname "$0")/.."
MAME_DIR="${MAME_DIR:-../mame-wasm}"
FILES="apple2gs.js apple2gs.wasm retro.js retro.wasm roms/apple2gs.zip roms/a2cffa2.zip roms/apple2e.zip roms/d2fdc.zip roms/a2diskiing.zip"
for f in $FILES; do
  [ -f "$MAME_DIR/$f" ] || { echo "missing $MAME_DIR/$f" >&2; exit 1; }
done
mkdir -p emu/roms
for f in $FILES; do cp "$MAME_DIR/$f" "emu/$f"; done
ls -lh emu emu/roms
