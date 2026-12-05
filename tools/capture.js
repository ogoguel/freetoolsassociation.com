// Dev-only screenshot capture for play.html (loaded only on localhost with ?capture=...).
// MAME saves native-resolution PNG snapshots at fixed emulated times (Lua frame notifier);
// the page uploads them to tools/serve.py (POST /__snap), then moves on to the next title.
//
//   play.html?id=<first>&capture=<id2>,<id3>,...      ("capture=" alone for a single title)

const FRAMES = [600, 1200, 1800, 2700, 3600, 4800]; // 10, 20, 30, 45, 60, 80 s at 60 Hz
const params = new URLSearchParams(location.search);

export const mameArgs = ["-snapshot_directory", "/snap", "-autoboot_script", "/capture.lua"];

export function preRun(FS) {
  // &keys=1: press Return halfway between snapshots, for titles that wait on a key
  const keys = params.get("keys") ? FRAMES.map((s, i) => Math.round((s + (FRAMES[i - 1] || 0)) / 2)) : [];
  const lua = `local shots = {${FRAMES.join(",")}}
local keys = {${keys.join(",")}}
local f = 0
capture_sub = emu.add_machine_frame_notifier(function()
  f = f + 1
  for _, s in ipairs(shots) do if f == s then manager.machine.video:snapshot() end end
  for _, k in ipairs(keys) do if f == k then manager.machine.natkeyboard:post("\\r") end end
end)
`;
  FS.writeFile("/capture.lua", lua);
}

function listPngs(FS, dir = "/snap") {
  let out = [];
  let names = [];
  try { names = FS.readdir(dir); } catch { return out; }
  for (const n of names) {
    if (n === "." || n === "..") continue;
    const p = dir + "/" + n;
    if (FS.isDir(FS.stat(p).mode)) out = out.concat(listPngs(FS, p));
    else if (n.endsWith(".png")) out.push(p);
  }
  return out.sort();
}

async function upload(id, n, blob) {
  await fetch(`/__snap?id=${encodeURIComponent(id)}&n=${n}`, { method: "POST", body: blob });
}

function next() {
  const queue = (params.get("capture") || "").split(",").filter(Boolean);
  if (!queue.length) {
    document.title = "CAPTURE DONE";
    fetch("/__snap?done=1", { method: "POST" });
    return;
  }
  const [id, ...rest] = queue;
  location.href = `play.html?id=${encodeURIComponent(id)}&capture=${rest.join(",")}${params.get("keys") ? "&keys=1" : ""}`;
}

// MAME: wait until every snapshot exists (or time out), upload them, continue with the queue.
export function afterStart(FS, app, status) {
  const t0 = Date.now();
  // hard-disk titles and the Apple IIe build run well below real time in the browser
  const slow = app.emulator.machine === "apple2e" || app.emulator.disks.some((d) => d.drive.startsWith("hard"));
  const limit = slow ? 480_000 : 240_000;
  const timer = setInterval(async () => {
    const files = listPngs(FS);
    status(`Capture: ${files.length}/${FRAMES.length} snapshots…`);
    if (files.length >= FRAMES.length || Date.now() - t0 > limit) {
      clearInterval(timer);
      for (let k = 0; k < files.length; k++) await upload(app.id, k + 1, new Blob([FS.readFile(files[k])], { type: "image/png" }));
      next();
    }
  }, 2000);
}

// js-dos: grab the canvas a few times.
export async function afterStartDos(ci, app) {
  const times = [4, 8, 14];
  let k = 0;
  for (const t of times) {
    await new Promise((r) => setTimeout(r, (t - (times[k - 1] || 0)) * 1000));
    // ci.screenshot() waits for a new frame, which a static screen never sends: read the 2D canvas instead
    const blob = await new Promise((r) => document.querySelector("canvas").toBlob(r, "image/png"));
    await upload(app.id, ++k, blob);
  }
  next();
}
