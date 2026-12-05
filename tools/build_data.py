#!/usr/bin/env python3
"""Build data/apps.json and copy media/downloads from the legacy FTA site sources.

One-shot migration script: reads the 2015 MySQL dump (programs + cheat tables), the
legacy .activegsxml files (screenshot lists) and the MAME disk mapping used by the
claude-fta WIP manager, then writes the static site's data.

Run from the repo root on the `legacy-2015` checkout content:
    python3 -I tools/build_data.py --legacy <dir with legacy files> [--wip <programs.json>]
"""
import argparse
import html
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


# Not flagged fta=1 in the 2015 database, but shown with the FTA productions
FTA_EXTRA = {"zip"}  # Zip NDA

# Extra Apple programs for the "Apple II & IIGS" tab that the crack/selection filter would leave out
OTHER_EXTRA = {"Protector"}  # Protector 3.0 (Sensible Software)

# Data disks that need a GS/OS system to start from: boot them with the GS/OS hard disk
# (from the "gs-os" title's archive) and say how to launch them
BOOT_WITH_GSOS = {"rgb-demo": "<p>Boots GS/OS from the hard disk: open the <b>RGB.DEMO</b> disk in the Finder and run <b>BOINK</b>.</p>"}

# Genre corrections over the 2015 database, by disk file name
GENRE_FIX = {"system6": "Tool"}  # GS/OS system disk, listed as a "Demo" in the database


# ---------------------------------------------------------------- SQL parsing
def sql_rows(sql: str, table: str):
    """Yield tuples from every `INSERT INTO `table` ... VALUES (...),(...);` statement."""
    for m in re.finditer(r"INSERT INTO `%s`[^\n]*\nVALUES\n" % re.escape(table), sql):
        i = m.end()
        n = len(sql)
        while i < n:
            while i < n and sql[i] in " \t\r\n,":
                i += 1
            if i >= n or sql[i] == ";":
                break
            assert sql[i] == "(", sql[i - 20:i + 20]
            i += 1
            row = []
            while True:
                while sql[i] in " \t\r\n":
                    i += 1
                if sql[i] == "'":
                    i += 1
                    buf = []
                    while True:
                        c = sql[i]
                        if c == "\\":
                            nxt = sql[i + 1]
                            buf.append({"n": "\n", "t": "\t", "r": "\r", "0": "\0"}.get(nxt, nxt))
                            i += 2
                        elif c == "'":
                            if sql[i + 1] == "'":
                                buf.append("'")
                                i += 2
                            else:
                                i += 1
                                break
                        else:
                            buf.append(c)
                            i += 1
                    row.append("".join(buf))
                else:
                    j = i
                    while sql[j] not in ",)":
                        j += 1
                    tok = sql[i:j].strip()
                    row.append(None if tok == "NULL" else int(tok) if re.fullmatch(r"-?\d+", tok) else tok)
                    i = j
                while sql[i] in " \t\r\n":
                    i += 1
                if sql[i] == ",":
                    i += 1
                    continue
                assert sql[i] == ")"
                i += 1
                break
            yield row


def fix_text(s: str) -> str:
    """The dump mixes UTF-8 and latin1; it was decoded as latin1, so re-decode UTF-8 sequences."""
    try:
        return s.encode("latin1").decode("utf8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s


# ---------------------------------------------------------------- HTML cleanup
ALLOWED = {"p", "b", "strong", "i", "em", "br", "a", "ul", "ol", "li", "u"}


def clean_html(s: str) -> str:
    s = fix_text(s).strip()
    # drop tags we don't allow, keep their text; keep only href on <a>
    def tag(m):
        closing, name, attrs = m.group(1), m.group(2).lower(), m.group(3) or ""
        if name not in ALLOWED:
            return " " if name in ("div", "center", "table", "tr", "td") else ""
        if closing:
            return f"</{name}>"
        if name == "a":
            href = re.search(r"""href\s*=\s*["']([^"']*)["']""", attrs, re.I)
            if not href:
                return ""
            url = href.group(1)
            if not re.match(r"https?://", url) or "freetoolsassociation.com" in url or "activegs" in url.lower():
                return "<a>"  # internal/legacy link: neutralised below
            return f'<a href="{html.escape(url)}" target="_blank" rel="noopener">'
        if name == "br":
            return "<br>"
        return f"<{name}>"

    s = re.sub(r"<(/?)\s*([a-zA-Z0-9]+)([^>]*)>", tag, s)
    s = re.sub(r"<a>(.*?)</a>", r"\1", s, flags=re.S)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\s*\n\s*", "\n", s).strip()
    if not s.startswith("<p>"):
        s = "<p>" + s + "</p>"
    s = s.replace("<p></i>", "<p><i>")
    s = re.sub(r"<p>\s*-?\s*</p>", "", s)
    return s


def slugify(title: str) -> str:
    s = title.lower().replace("][", "ii").replace("'", "")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s


# ---------------------------------------------------------------- disks
def guess_disks(zip_path: Path):
    """Fallback when the WIP manager has no mapping: pick disk images from the zip."""
    out = []
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            ext = info.filename.lower().rsplit(".", 1)[-1]
            if ext in ("2mg", "po", "hdv") and info.file_size > 900_000:
                out.append({"entry": info.filename, "drive": "hard1"})
            elif ext in ("2mg", "po") and info.file_size > 400_000:
                out.append({"entry": info.filename, "drive": "flop3"})
            elif ext in ("dsk", "do", "po", "nib") and info.file_size <= 300_000:
                out.append({"entry": info.filename, "drive": "flop1"})
    drives = {"flop1": ["flop1", "flop2"], "flop3": ["flop3", "flop4"], "hard1": ["hard1", "hard2"]}
    used = {"flop1": 0, "flop3": 0, "hard1": 0}
    res = []
    for d in out:
        k = d["drive"]
        if used[k] < 2:
            res.append({"entry": d["entry"], "drive": drives[k][used[k]]})
            used[k] += 1
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--legacy", required=True, type=Path, help="directory with the legacy site files")
    ap.add_argument("--wip", type=Path, default=Path.home() / "Code/claude-fta/tools/wip/programs.json")
    args = ap.parse_args()
    L = args.legacy

    sql = (L / "fta/mySQL/fta_2015-11-04.sql").read_bytes().decode("latin1")
    cols = ["titre", "an", "genre", "auteur", "texte", "platform", "missing", "file", "selection", "list",
            "fta", "crack", "bootslot", "nbdisk", "emulatorParam", "systemParam"]
    programs = [dict(zip(cols, r)) for r in sql_rows(sql, "programs")]
    cheats = [dict(zip(["prog", "combi", "description"], r)) for r in sql_rows(sql, "cheat")]
    print(f"programs: {len(programs)} rows, cheats: {len(cheats)}", file=sys.stderr)

    wip = {}
    if args.wip.exists():
        for lst in json.load(open(args.wip))["programs"].values():
            for p in lst:
                wip.setdefault(p["id"], p)

    media = ROOT / "media/apps"
    dl = ROOT / "downloads"
    media.mkdir(parents=True, exist_ok=True)
    dl.mkdir(parents=True, exist_ok=True)

    apps, problems = [], []
    for p in programs:
        f = (p["file"] or "").strip()
        if p["fta"] == 1 or f in FTA_EXTRA:
            collection = "fta"
        elif (p["platform"] in ("APPLE 2", "APPLE 2GS") and f and (L / "fta/img" / f"{f}.zip").exists()
              and (p["crack"] == 0 or p["selection"] == 1 or f in OTHER_EXTRA)):
            # the other Apple II/IIGS programs (old "ActiveGS selection"); cracks only if they were showcased
            collection = "other"
        else:
            continue
        title = fix_text(p["titre"])
        slug = slugify(title)
        zip_src = L / "fta/img" / f"{f}.zip"
        app = {
            "id": slug,
            "title": title,
            "year": p["an"],
            "genre": GENRE_FIX.get(f, (p["genre"] or "").title()),
            "collection": collection,
            "label": fix_text(p["auteur"] or "").strip(),
            "platform": "Apple IIGS" if p["platform"] == "APPLE 2GS" else "Apple II",
            "description": clean_html(p["texte"] or ""),
            "legacy": title.replace(" ", "_"),
            "highlight": "bestof" in (p["list"] or "") or "selection" in (p["list"] or ""),
        }

        # screenshots, from the legacy activegsxml
        shots = []
        cfg = L / "xml" / f"{f}.activegsxml"
        if cfg.exists():
            for url in re.findall(r'<pic type="screenshot"[^>]*>([^<]+)</pic>', cfg.read_text("utf8", "replace")):
                name = url.strip().rsplit("/", 1)[-1]
                srcf = L / "fta/images" / name
                if srcf.exists():
                    shots.append(srcf)
        if not shots:  # no legacy screenshot: use emulator captures (tools/pick_captures.py)
            shots = sorted((ROOT / "tools/captures" / slug).glob("*.png"))
        dest = media / slug
        if shots:
            dest.mkdir(exist_ok=True)
        app["shots"] = []
        for i, s in enumerate(shots):
            out = dest / f"{i + 1:02d}{s.suffix.lower()}"
            shutil.copyfile(s, out)
            app["shots"].append(str(out.relative_to(ROOT)))
        if not shots:
            problems.append(f"{title}: no screenshots")

        # download + emulator disks
        if zip_src.exists():
            out = dl / f"{slug}.zip"
            shutil.copyfile(zip_src, out)
            app["download"] = {"file": str(out.relative_to(ROOT)), "size": out.stat().st_size}
            w = wip.get(f)
            if w and w.get("disks"):
                disks = [{"entry": d["entry"], "drive": d["drive"]} for d in w["disks"]
                         if Path(d["src"]).stem == f]
                emu = {k: w[k] for k in ("args", "autoboot", "resolution") if w.get(k)}
                if w.get("mouse") is False:
                    emu["mouse"] = False
            else:
                disks, emu = guess_disks(zip_src), {}
                problems.append(f"{title}: disk mapping guessed {disks}")
            if any(d["drive"].startswith("hard") for d in disks):
                app["hardDisk"] = True  # booted from an IDE card in slot 7 (see assets/hdrom.js)
            with zipfile.ZipFile(zip_src) as z:
                names = [i.filename for i in z.infolist()]
            for d in disks:
                d["zipIndex"] = names.index(d["entry"])
            if disks:
                # Apple II software on 5.25" disks runs on an Apple IIe; everything else on the IIGS
                five = all(d["drive"] in ("flop1", "flop2") for d in disks)
                machine = "apple2e" if p["platform"] == "APPLE 2" and five else "apple2gs"
                app["emulator"] = {"machine": machine, "disks": disks, **emu}
        else:
            problems.append(f"{title}: no disk zip ({f})")

        src_zip = L / "fta/img" / f"{f}_src.zip"
        if src_zip.exists():
            out = dl / f"{slug}-source.zip"
            shutil.copyfile(src_zip, out)
            app["source"] = {"file": str(out.relative_to(ROOT)), "size": out.stat().st_size}

        eggs = [{"keys": fix_text(c["combi"]), "effect": fix_text(c["description"])}
                for c in cheats if c["prog"] == p["titre"]]
        if eggs:
            app["eggs"] = eggs
        apps.append(app)

    gsos = next(a for a in apps if a["id"] == "gs-os")
    for a in apps:
        if a["id"] in BOOT_WITH_GSOS:
            hd = dict(gsos["emulator"]["disks"][0], **{"from": "gs-os"})
            a["emulator"]["disks"].insert(0, hd)
            a["hardDisk"] = True
            a["description"] = (a["description"] or "") + BOOT_WITH_GSOS[a["id"]]
    add_pc_apps(L, apps)
    ids = [a["id"] for a in apps]
    assert len(ids) == len(set(ids)), "duplicate slugs"
    write_underground(L, problems)
    apps.sort(key=lambda a: (a["year"] or 9999, a["title"].lower()))
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data/apps.json").write_text(json.dumps({"apps": apps}, indent=1, ensure_ascii=False) + "\n", "utf8")
    print(f"wrote {len(apps)} apps", file=sys.stderr)
    for pb in problems:
        print("  ! " + pb, file=sys.stderr)


# PC demos (DELTA, 1992-93), run with js-dos. Year/label/genre as in the 2015 database (X3D, Blue Sky);
# descriptions from the readme.txt files inside the archives; screenshots from the old Bonus > PC Demos page.
PC_APPS = [
    {"id": "blue-sky", "title": "Blue Sky", "file": "bluesky", "legacy": "bluesky",
     "description": "<p>“Doomlike volumetric mapping!” Run it with <code>/t bozonew.blk</code> for the alternate texture, "
                    "or <code>/m</code> without sound.</p>",
     "shots": ["bluesky_2.png", "bluesky_3.png", "bluesky_4.png", "bluesky_5.png"], "commands": ["BLUESKY"]},
    {"id": "x3d", "title": "X3D", "file": "x3d", "legacy": "x3d",
     "description": "<p>“Multi-part mega demo on PC!” Run it with <code>/m</code> if the Sound Blaster player gives trouble.</p>",
     "shots": ["x3d.png", "x3d_2.png"], "commands": ["X3D"]},
    {"id": "delta-pc", "title": "DELTA PC disk", "file": "deltapc", "legacy": "deltapc",
     "description": "<p>The DELTA PC disk: a menu launching Blue Sky, X3D and the group’s smaller PC effects and intros.</p>",
     "shots": [], "commands": ["cd deltapc", "MENU.EXE"]},
]


def add_pc_apps(L: Path, apps):
    for e in PC_APPS:
        zip_src = L / "fta/img" / f"{e['file']}.zip"
        out = ROOT / "downloads" / f"{e['id']}.zip"
        shutil.copyfile(zip_src, out)
        shots = []
        srcs = [L / "fta/pic" / n for n in e["shots"]] or sorted((ROOT / "tools/captures" / e["id"]).glob("*.png"))
        if srcs:
            (ROOT / "media/apps" / e["id"]).mkdir(parents=True, exist_ok=True)
        for i, f in enumerate(srcs):
            o = ROOT / "media/apps" / e["id"] / f"{i + 1:02d}.png"
            shutil.copyfile(f, o)
            shots.append(str(o.relative_to(ROOT)))
        apps.append({
            "id": e["id"], "title": e["title"], "year": 1992, "genre": "Demo", "collection": "pc",
            "label": "DELTA", "platform": "PC (MS-DOS)", "description": e["description"], "legacy": e["legacy"],
            "highlight": False, "shots": shots,
            "download": {"file": str(out.relative_to(ROOT)), "size": out.stat().st_size},
            "emulator": {"machine": "dos", "commands": e["commands"]},
        })


def write_underground(L: Path, problems):
    """The legacy u.html gallery: crack screens, intros and tutorials, screenshots only."""
    page = (L / "u.html").read_text("utf8", "replace")
    entries = {}
    for title, url in re.findall(r'<img width="200" title="([^"]*)"[^>]*src="([^"]+)"', page):
        title = html.unescape(title)
        entries.setdefault(title, [])
        name = url.rsplit("/", 1)[-1]
        if name not in entries[title]:
            entries[title].append(name)
    dest = ROOT / "media/underground"
    dest.mkdir(parents=True, exist_ok=True)
    out = []
    for title, names in entries.items():
        slug = slugify(title)
        shots = []
        for i, n in enumerate(names):
            srcf = L / "fta/images" / n
            if not srcf.exists():
                problems.append(f"underground {title}: missing {n}")
                continue
            o = dest / f"{slug}-{i + 1}{srcf.suffix.lower()}"
            shutil.copyfile(srcf, o)
            shots.append(str(o.relative_to(ROOT)))
        if shots:
            out.append({"title": title, "shots": shots})
    (ROOT / "data/underground.json").write_text(json.dumps({"entries": out}, indent=1, ensure_ascii=False) + "\n", "utf8")
    print(f"wrote {len(out)} underground entries", file=sys.stderr)


if __name__ == "__main__":
    main()
