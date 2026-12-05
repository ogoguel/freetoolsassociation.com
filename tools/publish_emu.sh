#!/bin/sh
# Package emu/ (MAME wasm + ROMs, not in git) and publish it as a GitHub release asset,
# downloaded by .github/workflows/deploy-pages.yml at each deployment.
#   Usage: ./tools/sync_mame.sh && ./tools/publish_emu.sh [tag]     (default tag: emu-mame-0.289)
# A new MAME build -> new tag, then set the repo variable EMU_RELEASE_TAG (or change the default in the workflow).
set -eu
cd "$(dirname "$0")/.."
TAG="${1:-emu-mame-0.289}"
command -v gh >/dev/null || { echo "gh (GitHub CLI) is required: brew install gh && gh auth login" >&2; exit 1; }
[ -s emu/apple2gs.wasm ] || { echo "emu/ is empty: run tools/sync_mame.sh first" >&2; exit 1; }
TMP="$(mktemp -d)"
COPYFILE_DISABLE=1 tar --exclude .DS_Store -czf "$TMP/emu.tar.gz" emu
(cd "$TMP" && shasum -a 256 emu.tar.gz > emu.tar.gz.sha256)
ls -lh "$TMP"
if gh release view "$TAG" >/dev/null 2>&1; then
  gh release upload "$TAG" "$TMP/emu.tar.gz" "$TMP/emu.tar.gz.sha256" --clobber
else
  gh release create "$TAG" "$TMP/emu.tar.gz" "$TMP/emu.tar.gz.sha256" \
    --title "Emulator runtime ($TAG)" \
    --notes "MAME WebAssembly builds and ROM sets for emu/. Used by the GitHub Pages deployment; not part of the source tree."
fi
echo "Published $TAG. Re-run the 'Deploy to GitHub Pages' workflow to use it."
