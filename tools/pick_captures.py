#!/usr/bin/env python3
"""Turn raw emulator snapshots (tools/_snaps/<id>/NN.png, from tools/capture.js) into curated
screenshots in tools/captures/<id>/NN.png, which build_data.py uses for titles that have no
legacy screenshot.

- MAME saves the raw framebuffer: IIGS 704x231 and Apple IIe 560x192 are doubled vertically
  (the real displays double each scan line); js-dos captures are kept as-is.
- Frames that are (almost) blank or identical to an earlier frame are dropped.
- At most MAX frames are kept, preferring the later ones (past loaders and boot screens).

    python3 -I tools/pick_captures.py [id ...]      # default: every id in tools/_snaps
Review the result and delete bad frames by hand; re-running overwrites tools/captures/<id>/.
"""
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SNAPS = ROOT / "tools/_snaps"
OUT = ROOT / "tools/captures"
MAX = 4
MIN_BYTES = 1500  # PNGs of a blank screen compress to almost nothing (GS/OS splash is ~1.8 KB)


def size(p: Path):
    r = subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(p)], capture_output=True, text=True, check=True)
    vals = [int(line.split()[-1]) for line in r.stdout.splitlines() if "pixel" in line]
    return vals[0], vals[1]


def main(ids):
    for app in ids:
        src = SNAPS / app
        frames = sorted(src.glob("*.png"))
        seen, keep = set(), []
        for f in frames:
            data = f.read_bytes()
            h = hashlib.md5(data).hexdigest()
            if len(data) < MIN_BYTES or h in seen:
                continue
            seen.add(h)
            keep.append(f)
        keep = keep[-MAX:]
        dest = OUT / app
        shutil.rmtree(dest, ignore_errors=True)
        dest.mkdir(parents=True)
        for i, f in enumerate(keep, 1):
            w, h = size(f)
            o = dest / f"{i:02d}.png"
            if h * 2 < w:  # raw Apple framebuffer: double the lines
                subprocess.run(["sips", "-z", str(h * 2), str(w), str(f), "--out", str(o)], capture_output=True, check=True)
            else:
                shutil.copyfile(f, o)
        print(f"{app}: {len(frames)} raw -> {len(keep)} kept")


if __name__ == "__main__":
    main(sys.argv[1:] or sorted(p.name for p in SNAPS.iterdir() if p.is_dir()))
