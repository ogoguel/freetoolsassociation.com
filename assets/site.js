// Shared helpers for the FTA site (no build step, no dependencies).
export const GENRES = ["Demo", "Game", "Tool"];
export const COLLECTIONS = {
  fta: { name: "FTA", title: "Apple IIGS,<br>1987–1992.",
    intro: "The demos, games and tools written by the Free Tools Association, back when the Apple&nbsp;IIGS was the place to be. Play every one of them in your browser, or download the original disks." },
  other: { name: "Apple II & IIGS", title: "The wider scene.",
    intro: "Games, demos and tools by other groups and publishers, from the FTA’s own disk boxes: Apple&nbsp;II classics, the original IIGS Sales Demo, and on to the last Brutal Deluxe releases." },
  pc: { name: "PC", title: "DELTA on the PC.",
    intro: "The demos developed for the PC between 1992 and 1993, signed DELTA. They run in your browser in DOSBox." },
  beyond: { name: "2026 & beyond", title: "2026 &amp; beyond.",
    intro: "New productions for the Apple&nbsp;IIGS, made decades after the originals. Play them in your browser, or download the disks." },
};

let cache;
export async function loadApps() {
  if (!cache) cache = fetch("data/apps.json").then((r) => r.json()).then((d) => d.apps);
  return cache;
}

export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

export const kb = (n) => (n > 1e6 ? (n / 1e6).toFixed(1) + " MB" : Math.round(n / 1024) + " KB");

export const metaLine = (a) => [a.year, a.label, a.platform].filter(Boolean).map((x) => `<span>${esc(x)}</span>`).join("");

// Card/hero image, or a typographic placeholder when the legacy site had no screenshot.
export const shotHtml = (a, alt = "") => a.shots[0]
  ? `<img src="${esc(a.shots[0])}" alt="${esc(alt)}" loading="lazy">`
  : `<div class="noshot"><span>${esc(a.title)}</span></div>`;

export const PLAY_ICON = '<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M3 1.5v11l9.5-5.5z" fill="currentColor"/></svg>';

// Click-to-zoom for any [data-zoom] button, using a single <dialog>.
export function lightbox(root = document) {
  let dlg = document.querySelector("dialog.lightbox");
  if (!dlg) {
    dlg = document.createElement("dialog");
    dlg.className = "lightbox";
    dlg.innerHTML = "<img alt=''>";
    dlg.addEventListener("click", () => dlg.close());
    document.body.appendChild(dlg);
  }
  root.querySelectorAll("[data-zoom]").forEach((b) =>
    b.addEventListener("click", () => {
      dlg.querySelector("img").src = b.dataset.zoom;
      dlg.querySelector("img").alt = b.querySelector("img")?.alt || "";
      dlg.classList.toggle("photo", b.hasAttribute("data-photo"));
      dlg.showModal();
    }),
  );
}
