"""Build the profile README from profile.json, in a dark and a light palette that GitHub switches by theme.

    uv run --no-project --with pillow --with fonttools --with brotli python build.py

Two kinds of picture (JetBrains Mono; cards with 1px borders; one yellow accent):

- img/<theme>/upstream.svg: every repo with a merged upstream PR, in two columns that drift upwards forever, like the
  upstream column on dundysm.com. It is plain SVG and CSS, which GitHub plays inside an <img>: text as <text>, the font
  subset and the org logos inlined, each column drawn twice so the loop has no seam. Still with reduced motion.
- PNG slices for the rest: the in-progress strip and the project cards are laid out once in HTML, headless Chrome
  screenshots them at 2x in each palette, and each card becomes its own linked image. Artwork is cut from covers/*.png
  (old exports) or stills/*.jpg (16:9).

In the README every image is a <picture> (GitHub wraps it in <themed-picture>, so it follows the GitHub theme setting)
set inline, edge to edge, with align="top": GitHub strips style and bgcolor and pads floated images, and each line
of inline images gets a 24px strut, so no slice may be shorter than ~120px at 2x or phones show a seam.
"""
import base64, hashlib, html, io, json, os, pathlib, re, shutil, subprocess, textwrap

ROOT = pathlib.Path(__file__).resolve().parent
CACHE = ROOT / ".cache"
IMG = ROOT / "img"
USER = "dundysm"
RAW = f"https://raw.githubusercontent.com/{USER}/{USER}/main/"
CHROME = os.environ.get("CHROME") or shutil.which("google-chrome") or shutil.which("chromium") or r"C:\Program Files\Google\Chrome\Application\chrome.exe"
FONT_DIR = pathlib.Path(os.environ.get("JBMONO", "/usr/share/fonts/truetype/jetbrains-mono"))   # static JetBrains Mono .ttf files
W = 815            # css px of the contributions panel; the export is 1630px wide at 2x
CARD_W, CARD_H = 207, 386
SCALE = 2
MIN_BAND = 60      # css px; 120px at 2x stays above GitHub's 24px line strut down to phone width
MERGED = f"https://github.com/search?q=author%3A{USER}+is%3Apr+is%3Amerged+-user%3A{USER}&type=pullrequests"
OPEN = f"https://github.com/search?q=author%3A{USER}+is%3Apr+is%3Aopen+-user%3A{USER}&type=pullrequests"
SPEED = 14         # css px per second the upstream columns drift; slower than the site, because nothing here can pause it
VIEW = 560         # css px of upstream list on show

# dark = the export's palette on GitHub's dark page; light = GitHub's light theme greys with a deeper orange for contrast
THEMES = {
    "dark": dict(page="#0d1117", card="#10141b", border="#1e242e", sep="#1a2029", ink="#e6edf3", muted="#7d8590",
                 desc="#adbac7", accent="#f2c94c", tile="#29303a", pdesc="#8b949e", pill="#161c25", pillb="#262e3a",
                 pillt="#adbac7", artring="transparent"),
    "light": dict(page="#ffffff", card="#f6f8fa", border="#d1d9e0", sep="#e1e6eb", ink="#1f2328", muted="#59636e",
                  desc="#424a53", accent="#a37a00", tile="#d1d9e0", pdesc="#59636e", pill="#ffffff", pillb="#d1d9e0",
                  pillt="#424a53", artring="#d1d9e0"),
}

cfg = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))


def esc(s):
    return html.escape(s, quote=True)


def logo(org):
    """GitHub org avatar, 64x64, from logos/ (the same files as dundysm.com)."""
    return "data:image/webp;base64," + base64.b64encode((ROOT / "logos" / f"{org.lower()}.webp").read_bytes()).decode()


def art(path):
    """Artwork for a card: a 16:9 still as it is, or the panel of an export card, png (26..388, 26..251)."""
    from PIL import Image
    buf, im = io.BytesIO(), Image.open(ROOT / path).convert("RGB")
    (im if path.startswith("stills/") else im.crop((26, 26, 388, 251))).save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def tile(org, cls):
    return f'<span class="{cls}"><img src="{logo(org)}"></span>'


def band(inner, links, alts, cls="", cols=False):
    return (f"<div class=\"band {cls}\"{' data-cols' if cols else ''} data-links='{esc(json.dumps(links))}' "
            f"data-alts='{esc(json.dumps(alts))}'>{inner}</div>")


def fonts(text):
    """The three weights the SVG uses, subset to its own characters, as inline woff2."""
    from fontTools import subset
    from fontTools.ttLib import TTFont
    css = ""
    for w, name in ((400, "Regular"), (600, "SemiBold"), (700, "Bold")):
        f = TTFont(FONT_DIR / f"JetBrainsMono-{name}.ttf")
        o = subset.Options(); o.flavor = "woff2"; o.layout_features = []; o.hinting = False
        sub = subset.Subsetter(o); sub.populate(text=text); sub.subset(f)
        f.flavor = "woff2"; buf = io.BytesIO(); f.save(buf)
        css += (f"@font-face{{font-family:JBM;font-weight:{w};"
                f"src:url(data:font/woff2;base64,{base64.b64encode(buf.getvalue()).decode()}) format('woff2')}}")
    return css


def upstream(theme):
    """The two drifting columns, as one self-contained SVG."""
    T, CH = THEMES[theme], 0.6          # JetBrains Mono advances 0.6em
    TOP, CW = 31, (W - 13) / 2
    H = TOP + VIEW + 14
    logos, body, css, seen = {}, "", "", ""

    def t(x, y, size, fill, s, weight=400, anchor=""):
        nonlocal seen
        seen += s
        a = f' text-anchor="{anchor}"' if anchor else ""
        return f'<text x="{x:g}" y="{y:g}" font-size="{size}" fill="{fill}" font-weight="{weight}"{a} xml:space="preserve">{esc(s)}</text>'

    for c, col in enumerate(cfg["upstream"]):
        y, g = 0, ""
        for area in col:
            g += f'<rect x="20" y="{y + 25}" width="3" height="14" rx="1.5" fill="{T["accent"]}"/>' + t(35, y + 37, 14.5, T["ink"], area["label"], 700)
            y += 60
            for it in area["items"]:
                org, name = (v.lower() for v in it["repo"].split("/"))
                logos.setdefault(org, f"l{len(logos)}")
                g += f'<path d="M20 {y}.5H{CW - 20:g}" stroke="{T["sep"]}"/><use href="#{logos[org]}" x="20" y="{y + 12}"/>'
                pr = f"#{it['prs'][0]}"
                more = f" +{len(it['prs']) - 1}" if len(it["prs"]) > 1 else ""
                room = int((CW - 20 - 63.5) / (11 * CH)) - len(pr + more) - 2
                pre = f"{org} / "
                if len(pre + name) > room: pre = ""          # a long name goes without its org; the logo still says it
                assert len(pre + name) <= room, it["repo"]
                g += t(63.5, y + 26, 11, T["muted"], pre) if pre else ""
                g += t(63.5 + len(pre) * 11 * CH, y + 26, 11, T["ink"], name, 600)
                g += t(CW - 20 - len(more) * 11 * CH, y + 26, 11, T["accent"], pr, anchor="end")
                g += t(CW - 20, y + 26, 11, T["muted"], more.strip(), anchor="end") if more else ""
                lines = textwrap.wrap(it["desc"].replace("KiB", "kib"), int((CW - 20 - 63.5) / (13 * CH)), break_on_hyphens=False)
                for i, ln in enumerate(lines):
                    g += t(63.5, y + 47 + 19 * i, 13, T["desc"], ln)
                y += 33 + 19 * len(lines) + 14
            y += 14
        x = c * (CW + 13)
        css += f".c{c}{{animation:d{c} {y / SPEED:.0f}s linear infinite}}@keyframes d{c}{{to{{transform:translateY(-{y}px)}}}}"
        body += (f'<g transform="translate({x:g} {TOP})"><rect x=".5" y=".5" width="{CW - 1:g}" height="{VIEW - 1}" rx="12" fill="{T["card"]}"/>'
                 f'<g mask="url(#fade)"><g class="c{c}"><g id="col{c}">{g}</g><use href="#col{c}" y="{y}"/></g></g>'
                 f'<rect x=".5" y=".5" width="{CW - 1:g}" height="{VIEW - 1}" rx="12" fill="none" stroke="{T["border"]}"/></g>')
    label = "open source contributions"
    lab = f'<g letter-spacing="1.44">{t(0, 11, 12, T["accent"], label)}</g><path d="M{len(label) * (12 * CH + 1.44) + 17:g} 7.5H{W}" stroke="{T["border"]}"/>'
    defs = "".join(f'<g id="{i}"><rect width="34" height="34" rx="8" fill="#f4f1eb"/><image href="{logo(o)}" width="34" height="34" clip-path="url(#r)"/>'
                   f'<rect x=".5" y=".5" width="33" height="33" rx="7.5" fill="none" stroke="{T["tile"]}"/></g>' for o, i in logos.items())
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="JBM,ui-monospace,Menlo,Consolas,monospace">'
            f"<style>{fonts(''.join(sorted(set(seen))))}{css}@media(prefers-reduced-motion:reduce){{.c0,.c1{{animation:none}}}}</style>"
            f'<defs><clipPath id="r"><rect width="34" height="34" rx="8"/></clipPath>'
            f'<linearGradient id="f" x2="0" y2="1"><stop stop-color="#000"/><stop offset=".05" stop-color="#fff"/><stop offset=".9" stop-color="#fff"/><stop offset="1" stop-color="#000"/></linearGradient>'
            f'<mask id="fade" maskUnits="userSpaceOnUse" x="0" y="0" width="{CW:g}" height="{VIEW}"><rect width="{CW:g}" height="{VIEW}" fill="url(#f)"/></mask>{defs}</defs>'
            f"{lab}{body}</svg>")


def project(p):
    pills = "".join(f"<span>{esc(t)}</span>" for t in p["tags"])
    return (f'<div class="pc{" wide" if p.get("wide") else ""}"><div class="fr"></div><img class="art" src="{art(p["art"])}">'
            f'<div class="ptx"><div class="pt">{esc(p["title"])}</div><div class="pd">{esc(p["desc"])}</div></div>'
            f'<div class="pp">{pills}</div></div>')


def page(theme):
    """The in-progress strip and the project cards."""
    tiles = "".join(tile(o, "rt") for o in cfg["review_orgs"])
    out = [band(f'<div class="pg"><div class="hd2"><span class="mk"></span><span class="ti2">in progress</span></div>'
                f'<div class="rts">{tiles}</div></div><div class="lab built"><span>built</span></div>',
                [OPEN], ["in progress: open prs upstream; built"], "progress")]
    rows, used = [[]], 0
    for p in cfg["projects"]:           # four columns; a wide card takes two
        n = 2 if p.get("wide") else 1
        if used + n > 4: rows.append([]); used = 0
        rows[-1].append(p); used += n
    for row in rows:
        out.append(band("".join(project(p) for p in row), [p["href"] for p in row], [p["alt"] for p in row], "prow", cols=True))

    vars_ = ";".join(f"--{k}:{v}" for k, v in THEMES[theme].items())
    zoom = W / (4 * CARD_W)
    css = f"""
:root{{{vars_}}}
html,body{{margin:0;background:var(--page);color:var(--ink);font-family:'JetBrains Mono',monospace}}
#panel{{width:{W}px}}
.lab{{display:flex;gap:17px;height:31px;align-items:flex-start;font-size:12px;line-height:14px;letter-spacing:.12em;color:var(--accent)}}
.lab:after{{content:"";flex:1;height:1px;background:var(--border);margin-top:7px}}
.lab.built{{height:auto;margin-top:16px;padding-bottom:6px}}
.mk{{width:3px;height:14px;border-radius:2px;margin-right:12px;flex:none;background:var(--accent)}}
.rt img{{width:100%;height:100%;object-fit:cover;display:block}}
.pg{{background:var(--card);border:1px solid var(--border);border-radius:12px;height:100px;box-sizing:border-box;padding:17px 22px 0}}
.hd2{{display:flex;align-items:center;height:20px}}
.ti2{{font-weight:700;font-size:16px;line-height:20px}}
.rts{{display:flex;gap:9px;margin-top:10px}}
.rt{{width:35px;height:35px;border-radius:8px;border:1px solid var(--tile);overflow:hidden;background:#f4f1eb;box-sizing:border-box;display:block}}
.prow{{display:flex;width:{4 * CARD_W}px;zoom:{zoom}}}
.pc{{position:relative;width:{CARD_W}px;height:{CARD_H}px;flex:none}}
.fr{{position:absolute;left:6px;top:6px;width:195px;height:375px;box-sizing:border-box;border:1px solid var(--border);border-radius:13px;background:var(--card)}}
.art{{position:absolute;left:13px;top:13px;width:181px;height:112.5px;border-radius:7px;box-shadow:0 0 0 1px var(--artring)}}
.wide{{width:{2 * CARD_W}px}}
.wide .fr{{width:402px}}
.wide .art{{width:388px;height:218.25px}}
.ptx{{position:absolute;left:21px;top:136.75px;width:166px}}
.pt{{font-weight:700;font-size:13.75px;line-height:18.5px}}
.pd{{font-size:11px;line-height:16.5px;color:var(--pdesc);margin-top:6.05px;text-wrap:pretty}}
.pp{{position:absolute;left:21px;width:166px;bottom:18px;display:flex;flex-wrap:wrap;gap:5px}}
.wide .ptx{{top:243px;width:372px}}
.wide .pp{{width:372px}}
.pp span{{height:18px;line-height:18px;padding:0 8px;border:1px solid var(--pillb);background:var(--pill);border-radius:10px;font-size:10px;color:var(--pillt)}}
"""
    js = """<script>
addEventListener('load', () => document.fonts.ready.then(() => {
  const P = document.getElementById('panel').getBoundingClientRect();
  const bands = [...document.querySelectorAll('.band')].map(b => {
    const r = b.getBoundingClientRect();
    const box = b.hasAttribute('data-cols') ? b : b.querySelector('[data-cols]');
    let cuts = [0, P.width];
    if (box) { const k = [...box.children].map(c => c.getBoundingClientRect());
               cuts = [0, ...k.slice(1).map((c, i) => (k[i].right + c.left) / 2), P.width]; }
    return {y0: r.top, y1: r.bottom, cuts, links: JSON.parse(b.dataset.links), alts: JSON.parse(b.dataset.alts)};
  });
  const pre = document.createElement('pre'); pre.id = 'layout'; pre.style.display = 'none';
  pre.textContent = JSON.stringify({W: P.width, H: P.height, bands}); document.body.appendChild(pre);
}));
</script>"""
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{css}</style></head>'
            f'<body><div id="panel">{"".join(out)}</div>{js}</body></html>')


def chrome(src, *args):
    return subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--disable-lcd-text", "--no-sandbox",
                           f"--user-data-dir={CACHE / 'chrome'}", "--virtual-time-budget=8000", *args, src.as_uri()],
                          check=True, capture_output=True, text=True, encoding="utf-8").stdout


def render(theme):
    from PIL import Image
    src = CACHE / f"panel-{theme}.html"
    src.write_text(page(theme), encoding="utf-8")
    w = W
    dom = chrome(src, f"--window-size={w},6000", "--dump-dom")
    layout = json.loads(html.unescape(re.search(r'<pre id="layout"[^>]*>(.*?)</pre>', dom, re.S).group(1)))
    shot = CACHE / f"panel-{theme}.png"
    chrome(src, f"--force-device-scale-factor={SCALE}", f"--window-size={w},{int(layout['H']) + 1}", f"--screenshot={shot}")
    return layout, Image.open(shot).convert("RGB")


def picture(href, name, ver, width, alt):
    return (f'<a href="{esc(href)}"><picture><source media="(prefers-color-scheme: dark)" srcset="{RAW}img/dark/{name}?v={ver["dark"]}">'
            f'<img src="{RAW}img/light/{name}?v={ver["light"]}" width="{width}" align="top" alt="{esc(alt)}"></picture></a>')


def build():
    CACHE.mkdir(exist_ok=True)
    renders = {t: render(t) for t in THEMES}
    layout = renders["dark"][0]
    assert json.dumps(layout) == json.dumps(renders["light"][0]), "the two palettes laid out differently"

    for t in THEMES:
        (IMG / t).mkdir(parents=True, exist_ok=True)
        for old in (IMG / t).glob("*.*"):
            old.unlink()
    for old in IMG.glob("*.png"):
        old.unlink()
    px = lambda v: round(v * SCALE)
    ver = {}
    for t in THEMES:
        f = IMG / t / "upstream.svg"
        f.write_text(upstream(t), encoding="utf-8")
        ver[t] = hashlib.md5(f.read_bytes()).hexdigest()[:8]
    names = ", ".join(it["repo"].lower() for col in cfg["upstream"] for a in col for it in a["items"])
    cells = [picture(MERGED, "upstream.svg", ver, "100%", f"open source contributions: merged pull requests in {names}")]
    for bi, b in enumerate(layout["bands"]):
        assert b["y1"] - b["y0"] >= MIN_BAND, f"band {bi} is {b['y1'] - b['y0']:.0f}px; GitHub's line strut would show a seam"
        cuts = b["cuts"]
        for ci, (x0, x1) in enumerate(zip(cuts, cuts[1:])):
            name = f"{bi:02d}-{ci}.png"
            box = (px(x0), px(b["y0"]), px(x1), px(b["y1"]))
            ver = {}
            for t, (_, full) in renders.items():
                full.crop(box).save(IMG / t / name, optimize=True)
                # content hash in the URL: browsers cache raw images under their URL, so a changed slice needs a new one
                ver[t] = hashlib.md5((IMG / t / name).read_bytes()).hexdigest()[:8]
            # width from the crop's own pixel width, so every slice in a band scales to exactly the same height
            pct = "100%" if len(cuts) == 2 else f"{int((box[2] - box[0]) / px(layout['W']) * 100 * 10000) / 10000}%"
            cells.append(picture(b["links"][ci], name, ver, pct, b["alts"][ci]))

    (ROOT / "README.md").write_text("<p>" + "".join(cells) + "</p>\n", encoding="utf-8")
    kb = sum(p.stat().st_size for p in IMG.rglob("*.*")) // 1024
    print(f"README.md: {len(cells)} pictures, {len(layout['bands'])} bands, img/ {kb} KB (both palettes), shortest band "
          f"{min(b['y1'] - b['y0'] for b in layout['bands']):.0f}px css")


if __name__ == "__main__":
    build()
