#!/usr/bin/env python3
"""Generate the crawlable parts of the site from data/apps.json.

    python3 -I tools/build_pages.py

Writes:
  apps/<id>.html  one static page per app (full text, screenshots, meta tags, schema.org JSON-LD)
  index.html      the FTA cards between <!-- apps:start --> and <!-- apps:end --> (JS re-renders them)
  sitemap.xml     home, gallery and every app page, with lastmod
  llms.txt        a Markdown summary of the site for AI tools
  footers         "Updated <today>" in every page footer
  *.html          stamps assets/ links with a content hash (assets/style.css?v=1a2b3c4d5e) so browsers
                  can cache them for a year and still pick up a new version on the next page load

Run it again after editing data/apps.json or anything in assets/. No dependencies.
"""
import datetime
import hashlib
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://www.freetoolsassociation.com/"
COLLECTIONS = {  # keep in sync with COLLECTIONS in assets/site.js
    "fta": ("FTA", "./"),
    "other": ("Apple II & IIGS", "./?c=other"),
    "pc": ("PC", "./?c=pc"),
    "beyond": ("2026 & beyond", "./?c=beyond"),
}
PLAY_ICON = '<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M3 1.5v11l9.5-5.5z" fill="currentColor"/></svg>'
FOOTER = """<footer class="site-footer"><div class="wrap">
  <span>© 1987–2026 Free Tools Association · <a href="mailto:webmaster@freetoolsassociation.com">webmaster@freetoolsassociation.com</a> · <a href="http://legacy.freetoolsassociation.com">Legacy site</a></span>
  <span>Apps: <a href="https://apps.apple.com/app/activegs-best-of-fta/id405115025" target="_blank" rel="noopener">iPhone &amp; iPad</a> · <a href="https://github.com/ogoguel/activegs-ios/releases/latest" target="_blank" rel="noopener">Mac</a></span>
  <span>In-browser emulation by <a href="https://www.mamedev.org/" target="_blank" rel="noopener">MAME</a> and <a href="https://js-dos.com/" target="_blank" rel="noopener">js-dos</a></span>
</div></footer>"""

esc = lambda s: html.escape(str(s if s is not None else ""), quote=True)


def kb(n):
    return f"{n / 1e6:.1f} MB" if n > 1e6 else f"{round(n / 1024)} KB"


def plain(fragment):
    """HTML description -> one line of plain text."""
    text = re.sub(r"<[^>]+>", " ", fragment or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def summary(a, limit=158):
    text = plain(a["description"])
    if text:
        if len(text) > limit:
            text = text[:limit].rsplit(" ", 1)[0].rstrip(",;:.!") + "…"
        return text
    kind = (a["genre"] or "program").lower()
    article = "an" if a["platform"][:1].upper() in "AEIOU" else "a"
    by = f" by {a['label']}" if a["label"] else ""
    year = f" ({a['year']})" if a["year"] else ""
    return f"{a['title']}, {article} {a['platform']} {kind}{by}{year}."


def meta_line(a):
    return "".join(f"<span>{esc(x)}</span>" for x in (a["year"], a["label"], a["platform"]) if x)


def shot_html(a, alt=""):
    if a["shots"]:
        return f'<img src="{esc(a["shots"][0])}" alt="{esc(alt)}" loading="lazy">'
    return f'<div class="noshot"><span>{esc(a["title"])}</span></div>'


def page_url(a):
    return f"apps/{a['id']}.html"


def json_ld(a):
    data = {
        "@context": "https://schema.org",
        "@type": "VideoGame" if a["genre"] == "Game" else "SoftwareApplication",
        "name": a["title"],
        "url": SITE + page_url(a),
        "description": summary(a, 500),
        "operatingSystem": a["platform"],
        "applicationCategory": "GameApplication" if a["genre"] == "Game" else "MultimediaApplication" if a["genre"] == "Demo" else "DeveloperApplication" if a["genre"] == "Tool" else None,
        "datePublished": str(a["year"]) if a["year"] else None,
        "publisher": {"@type": "Organization", "name": a["label"]} if a["label"] else None,
        "image": [SITE + s for s in a["shots"]] or None,
    }
    if a["genre"] == "Game":
        data["gamePlatform"] = a["platform"]
    data = {k: v for k, v in data.items() if v is not None}
    return json.dumps(data, ensure_ascii=False, indent=1).replace("</", "<\\/")


def app_page(a, prev, nxt):
    title = a["title"] + (f" ({a['year']})" if a["year"] else "")
    desc = summary(a)
    url = SITE + page_url(a)
    image = SITE + a["shots"][0] if a["shots"] else SITE + "media/team/logofta.gif"
    coll_name, coll_url = COLLECTIONS[a["collection"]]
    genre_link = ""
    if a["genre"]:
        sep = "?" if a["collection"] == "fta" else "&"
        genre_link = f' / <a href="{esc(coll_url)}{sep}type={esc(a["genre"])}">{esc(a["genre"])}s</a>'

    actions = "".join(filter(None, [
        a.get("emulator") and f'<a class="btn primary" href="play.html?id={esc(a["id"])}">{PLAY_ICON} Play in browser</a>',
        a.get("download") and f'<a class="btn" href="{esc(a["download"]["file"])}" download>Download disk <small>{kb(a["download"]["size"])}</small></a>',
        a.get("source") and f'<a class="btn" href="{esc(a["source"]["file"])}" download>Source code <small>{kb(a["source"]["size"])}</small></a>',
    ]))
    hd_note = ('<p class="note">Hard-disk image: it boots from an emulated IDE card in slot 7 and can take 30 seconds or so to load.</p>'
               if a.get("hardDisk") else "")
    prose = f'<div class="prose" style="margin-top:32px">{a["description"]}</div>' if a["description"] else ""
    video = ""
    if a.get("video"):
        v = a["video"]
        video = (f'<h2 class="section">{esc(v["title"])}</h2><video class="clip" controls playsinline preload="none" '
                 f'poster="{esc(v["poster"])}" src="{esc(v["file"])}" aria-label="{esc(a["title"])}: {esc(v["title"])}"></video>'
                 f'<p class="note">{esc(v["caption"])}</p>')
    shots = ""
    if len(a["shots"]) > 1:
        shots = '<h2 class="section">Screenshots</h2><div class="shots">' + "".join(
            f'<button data-zoom="{esc(s)}"><img src="{esc(s)}" alt="{esc(a["title"])} screenshot {k}" loading="lazy"></button>'
            for k, s in enumerate(a["shots"], 1)) + "</div>"
    eggs = ""
    if a.get("eggs"):
        eggs = '<h2 class="section">Easter eggs</h2><table class="eggs"><tbody>' + "".join(
            f"<tr><td>{esc(e['keys'])}</td><td>{esc(e['effect'])}</td></tr>" for e in a["eggs"]) + "</tbody></table>"

    def pager(x, d):
        if not x:
            return "<span></span>"
        style = ' style="text-align:right"' if d == "next" else ""
        label = "Next →" if d == "next" else "← Previous"
        return f'<a href="{page_url(x)}"{style}>{label}<b>{esc(x["title"])}</b></a>'

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<base href="../">
<title>{esc(title)} · Free Tools Association</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(url)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Free Tools Association">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(url)}">
<meta property="og:image" content="{esc(image)}">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="assets/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="assets/style.css">
<script type="application/ld+json">
{json_ld(a)}
</script>
</head>
<body>
<!-- Generated by tools/build_pages.py from data/apps.json: edit the data, not this file. -->
<header class="site-header"><div class="wrap">
  <a class="brand" href="./">FTA<small>Free Tools Association</small></a>
  <nav class="site-nav"><a href="./" aria-current="page">Apps</a><a href="about.html">About</a></nav>
</div></header>

<main class="wrap" id="main">
  <p class="crumbs"><a href="{esc(coll_url)}">{esc(coll_name)}</a>{genre_link}</p>
  <section class="app-head">
    <div>
      <span class="tag">{esc(a["genre"] or a["platform"])}</span>
      <h1>{esc(a["title"])}</h1>
      <div class="meta">{meta_line(a)}</div>
      <div class="actions">{actions}</div>
      {hd_note}
      {prose}
    </div>
    <div class="hero-shot">{shot_html(a, a["title"])}</div>
  </section>{video and chr(10) + '  ' + video}
  {shots}
  {eggs}
  <nav class="pager">{pager(prev, "prev")}{pager(nxt, "next")}</nav>
</main>

{FOOTER}
<script type="module">
import {{ lightbox }} from "./assets/site.js";
lightbox();
</script>
</body>
</html>
"""


def card(a):
    play = f'<span class="play" title="Playable in the browser">{PLAY_ICON}</span>' if a.get("emulator") else ""
    return (f'<a class="card" href="{page_url(a)}">\n    <div class="shot">{shot_html(a)}{play}</div>\n'
            f'    <h3>{esc(a["title"])}</h3>\n    <div class="meta">{meta_line(a)}</div>\n  </a>')


def index_cards(apps):
    out, year = [], object()
    for a in apps:
        if a["collection"] != "fta":
            continue
        y = a["year"] or "Undated"
        if y != year:
            year = y
            out.append(f'<h2 class="year-head">{esc(y)}</h2>')
        out.append(card(a))
    return "\n".join(out)


def sitemap(apps, today):
    urls = ["", "?c=other", "?c=pc", "?c=beyond", "?c=apps", "about.html"] + [page_url(a) for a in apps]
    body = "\n".join(f"  <url><loc>{esc(SITE + u)}</loc><lastmod>{today}</lastmod></url>" for u in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{body}\n</urlset>\n'


def llms(apps):
    lines = [
        "# Free Tools Association (FTA)",
        "",
        "> Archive of the Apple II and Apple IIGS demos, games and tools made by the Free Tools Association (FTA), "
        "a French group active from 1987 to 1992, with releases under the ACS and SSS labels, plus other Apple II/IIGS "
        "programs from their disk boxes and their later PC demos (DELTA). Every title can be played in the browser "
        "(MAME or js-dos emulation) or downloaded as original disk images.",
        "",
        "## Pages",
        "",
        f"- [Apps]({SITE}): FTA productions, by year",
        f"- [Apple II & IIGS]({SITE}?c=other): other groups and publishers",
        f"- [PC]({SITE}?c=pc): the DELTA demos for the PC (1992–1993)",
        f"- [2026 & beyond]({SITE}?c=beyond): new productions for the Apple IIGS",
        f"- [iOS & Mac apps]({SITE}?c=apps): Best Of FTA for iPhone and iPad (App Store), ActiveGS and Best Of FTA for Mac (GitHub releases), and the source code",
        f"- [About]({SITE}about.html): the team, labels, membership cards, photos, press clippings, reviews and ads, underground crack screens",
        f"- [Catalog as JSON]({SITE}data/apps.json): machine-readable list of every title",
    ]
    for key, heading in (("fta", "FTA productions"), ("other", "Other Apple II & IIGS programs"), ("pc", "PC demos"), ("beyond", "2026 & beyond")):
        lines += ["", f"## {heading}", ""]
        for a in (x for x in apps if x["collection"] == key):
            bits = ", ".join(str(x) for x in (a["year"], a["label"], a["platform"], a["genre"]) if x)
            text = plain(a["description"])
            first = re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0] if text else ""
            lines.append(f"- [{a['title']}]({SITE}{page_url(a)}): {bits}" + (f". {first}" if first else ""))
    return "\n".join(lines) + "\n"


def stamp_updated(day):
    """Write (or refresh) "Updated <date>" in the footer of every page that has one."""
    span = f'<span class="updated">Updated <time datetime="{day.isoformat()}">{day:%B} {day.day}, {day.year}</time></span>'
    for page in [*ROOT.glob("*.html"), *(ROOT / "apps").glob("*.html")]:
        old = page.read_text()
        if "site-footer" not in old:
            continue
        if '<span class="updated">' in old:
            new = re.sub(r'<span class="updated">.*?</span>', span, old, count=1)
        else:
            new = old.replace("\n</div></footer>", f"\n  {span}\n</div></footer>", 1)
        if new != old:
            page.write_text(new)


def stamp_assets():
    """Point every HTML page at assets/<file>?v=<content hash>; returns the number of pages changed."""
    versions = {f.name: hashlib.sha256(f.read_bytes()).hexdigest()[:10]
                for f in (ROOT / "assets").iterdir() if f.suffix in (".css", ".js", ".svg")}
    pattern = re.compile(r"assets/(" + "|".join(map(re.escape, versions)) + r")(\?v=[0-9a-f]+)?(?=[\"'])")
    changed = 0
    for page in [*ROOT.glob("*.html"), *(ROOT / "apps").glob("*.html")]:
        old = page.read_text()
        new = pattern.sub(lambda m: f"assets/{m[1]}?v={versions[m[1]]}", old)
        if new != old:
            page.write_text(new)
            changed += 1
    return changed


def main():
    apps = json.loads((ROOT / "data/apps.json").read_text())["apps"]
    day = datetime.date.today()
    today = day.isoformat()

    out = ROOT / "apps"
    out.mkdir(exist_ok=True)
    keep = set()
    for key in COLLECTIONS:
        group = [a for a in apps if a["collection"] == key]
        for i, a in enumerate(group):
            name = f"{a['id']}.html"
            keep.add(name)
            (out / name).write_text(app_page(a, group[i - 1] if i else None, group[i + 1] if i + 1 < len(group) else None))
    for stale in out.glob("*.html"):
        if stale.name not in keep:
            stale.unlink()

    index = ROOT / "index.html"
    s = index.read_text()
    s, n = re.subn(r"(<!-- apps:start -->).*?(<!-- apps:end -->)",
                   lambda m: f"{m[1]}\n{index_cards(apps)}\n{m[2]}", s, flags=re.S)
    if n != 1:
        raise SystemExit("index.html: <!-- apps:start --> / <!-- apps:end --> markers not found")
    index.write_text(s)

    (ROOT / "sitemap.xml").write_text(sitemap(apps, today))
    (ROOT / "llms.txt").write_text(llms(apps))
    stamp_updated(day)
    stamped = stamp_assets()
    print(f"{len(keep)} app pages, index cards, sitemap.xml, llms.txt; asset links versioned ({stamped} pages touched)")


if __name__ == "__main__":
    main()
