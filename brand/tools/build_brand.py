#!/usr/bin/env python3
"""Génère les sources graphiques de la marque (logo, icône d'app, icônes, motif).

Usage :
    pip install fonttools
    python brand/tools/build_brand.py chemin/vers/SchibstedGrotesk[wght].ttf

La police Schibsted Grotesk (SIL Open Font License) se télécharge depuis Google Fonts
(https://fonts.google.com/specimen/Schibsted+Grotesk). Le logotype est vectorisé : les SVG
produits n'ont plus besoin de la police.

Le nom « mire » est provisoire. Pour un autre nom, changer WORD ci-dessous et
relancer : tout est régénéré (logotype, déclinaisons, icône d'app).
"""
import json
import random
import sys
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[1]
TOK = json.loads((ROOT / "tokens" / "tokens.json").read_text())

WORD = "mire"          # nom provisoire
WGHT = 600              # Schibsted Grotesk SemiBold (proposition S de Tangify)
TRACK = -18             # approche légèrement serrée, en unités de fonte

INK = TOK["color"]["encre"]["$value"]
PAPER = TOK["color"]["page"]["$value"]
WHITE = "#FFFFFF"
ORANGE = TOK["color"]["chene"]["$value"]
PIECE = TOK["color"]["aplat"]["$value"]
TRAIT = TOK["color"]["trait-opaque"]["$value"]


def fmt(v):
    return f"{v:.2f}".rstrip("0").rstrip(".")


def svg(w, h, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {fmt(w)} {fmt(h)}" '
            f'width="{fmt(w)}" height="{fmt(h)}" role="img" aria-label="{title}">\n'
            f'<title>{title}</title>\n{body}\n</svg>\n')


# ---------------------------------------------------------------- logotype
def wordmark(font_path):
    """Renvoie (path_d, dot_rect, largeur, hauteur) en unités de fonte, y vers le bas."""
    vf = TTFont(font_path)
    f = instantiateVariableFont(vf, {"wght": WGHT})
    gs = f.getGlyphSet()
    cmap = f.getBestCmap()
    hmtx = f["hmtx"]
    asc = f["OS/2"].sCapHeight or 700
    names = []
    for ch in WORD:
        n = cmap[ord(ch)]
        if ch == "i":
            n = "dotlessi"
        names.append(n)
    # point du i : contour le plus haut du glyphe « i »
    rec = DecomposingRecordingPen(gs)
    gs[cmap[ord("i")]].draw(rec)
    contours, cur = [], []
    for op, args in rec.value:
        cur.append((op, args))
        if op in ("closePath", "endPath"):
            contours.append(cur)
            cur = []
    def cbounds(c):
        pts = [p for _, a in c for p in a]
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)
    dot = max((cbounds(c) for c in contours), key=lambda b: b[1])
    # stem du i (largeur du fût) pour faire un point carré de même chasse
    bp = BoundsPen(gs); gs["dotlessi"].draw(bp)
    stem = bp.bounds[2] - bp.bounds[0]

    pen = SVGPathPen(gs)
    x = 0
    dot_rect = None
    top = dot[3]
    for n in names:
        tp = TransformPen(pen, (1, 0, 0, -1, x, top))
        gs[n].draw(tp)
        if n == "dotlessi":
            bpi = BoundsPen(gs); gs[n].draw(bpi)
            dx0 = x + bpi.bounds[0]
            dot_rect = (dx0, top - dot[3], stem, stem)
        x += hmtx[n][0] + TRACK
    # bornes réelles
    bp = BoundsPen(gs)
    width = x - TRACK
    first = BoundsPen(gs); gs[names[0]].draw(first)
    lsb = first.bounds[0]
    last = BoundsPen(gs); gs[names[-1]].draw(last)
    rsb = hmtx[names[-1]][0] - last.bounds[2]
    height = top  # de la ligne de base au haut du point
    return pen.getCommands(), dot_rect, lsb, width - rsb, height


# ---------------------------------------------------------------- symbole
def symbol(x, y, s, ink, paper, orange, frame=False):
    """Symbole « point de mire » : une case de damier ChArUco vue de près.
    Deux cases encre qui se touchent par un coin ; le coin (le point que le
    moteur mesure vraiment) est marqué par le point orange."""
    h = s / 2
    r = s * 0.115
    k = s * 0.045  # liseré de détourage du point
    parts = []
    if frame:
        parts.append(f'<rect x="{fmt(x)}" y="{fmt(y)}" width="{fmt(s)}" height="{fmt(s)}" fill="{paper}"/>')
    parts.append(f'<path d="M{fmt(x)} {fmt(y)}h{fmt(h)}v{fmt(h)}h{fmt(h)}v{fmt(h)}h{fmt(-h)}v{fmt(-h)}h{fmt(-h)}z" fill="{ink}"/>')
    parts.append(f'<circle cx="{fmt(x+h)}" cy="{fmt(y+h)}" r="{fmt(r+k)}" fill="{paper}"/>')
    parts.append(f'<circle cx="{fmt(x+h)}" cy="{fmt(y+h)}" r="{fmt(r)}" fill="{orange}"/>')
    return "\n".join(parts)


def build_logos(font_path):
    d, dot, x0, x1, hgt = wordmark(font_path)
    out = ROOT / "logo"
    wm_w = x1 - x0
    S = hgt  # le symbole fait la hauteur du logotype (ligne de base -> haut du point)
    case = S / 2            # une case = unité de la grille du logo
    gap = case * 0.5
    clear = case            # zone de protection = une case sur tous les côtés

    def wm(ink, orange, ox, oy, scale=1.0):
        return (f'<g transform="translate({fmt(ox - x0*scale)} {fmt(oy)}) scale({fmt(scale)})">'
                f'<path d="{d}" fill="{ink}"/>'
                f'<circle cx="{fmt(dot[0]+dot[2]/2)}" cy="{fmt(dot[1]+dot[3]/2)}" r="{fmt(dot[2]*0.62)}" fill="{orange}"/></g>')

    variants = {
        "couleur": (INK, PAPER, ORANGE, None),
        "inverse": (PAPER, INK, ORANGE, INK),
        "noir": (INK, WHITE, INK, None),
        "blanc": (WHITE, INK, WHITE, INK),
    }
    meta = {}
    for name, (ink, knock, orange, bg) in variants.items():
        bgrect = lambda w, h: (f'<rect width="{fmt(w)}" height="{fmt(h)}" fill="{bg}"/>' if bg else "")
        # monochrome : le point est évidé (couleur du fond) plutôt que plein
        mono = name in ("noir", "blanc")
        dot_fill = ink if not mono else ink
        knock_fill = knock if not mono else (WHITE if name == "noir" else INK)
        # horizontal
        W = clear*2 + S + gap + wm_w
        H = clear*2 + S
        body = bgrect(W, H) + symbol_mono(clear, clear, S, ink, knock_fill, orange, mono) + wm(ink, dot_fill if mono else orange, clear + S + gap, clear)
        (out / f"logo-horizontal-{name}.svg").write_text(svg(W, H, body, "Logo mire"))
        meta["horizontal"] = {"w": W, "h": H}
        # vertical
        W2 = clear*2 + max(S*1.6, wm_w)
        H2 = clear*2 + S*1.6 + gap*1.4 + S
        sx = (W2 - S*1.6)/2
        body = bgrect(W2, H2) + symbol_mono(sx, clear, S*1.6, ink, knock_fill, orange, mono) + wm(ink, dot_fill if mono else orange, (W2-wm_w)/2, clear + S*1.6 + gap*1.4)
        (out / f"logo-vertical-{name}.svg").write_text(svg(W2, H2, body, "Logo mire"))
        # symbole seul
        W3 = clear*2 + S
        body = bgrect(W3, W3) + symbol_mono(clear, clear, S, ink, knock_fill, orange, mono)
        (out / f"symbole-{name}.svg").write_text(svg(W3, W3, body, "Symbole mire"))
        # logotype seul
        W4 = clear*2 + wm_w
        body = bgrect(W4, H) + wm(ink, dot_fill if mono else orange, clear, clear)
        (out / f"logotype-{name}.svg").write_text(svg(W4, H, body, "Logotype mire"))
    # construction (zone de protection et grille), pour la charte
    W = clear*2 + S + gap + wm_w
    H = clear*2 + S
    g = []
    g.append(f'<rect x="0" y="0" width="{fmt(W)}" height="{fmt(H)}" fill="none" stroke="{INK}" stroke-width="{fmt(S/90)}" stroke-dasharray="{fmt(S/30)} {fmt(S/30)}"/>')
    for i in range(int(W/case)+1):
        pass
    g.append(f'<rect x="{fmt(clear)}" y="{fmt(clear)}" width="{fmt(W-2*clear)}" height="{fmt(S)}" fill="none" stroke="{INK}" stroke-width="{fmt(S/120)}"/>')
    # cases témoins de la zone de protection
    for (cx, cy) in [(0, 0), (W-case, 0), (0, H-case), (W-case, H-case)]:
        g.append(f'<rect x="{fmt(cx)}" y="{fmt(cy)}" width="{fmt(case)}" height="{fmt(case)}" fill="{ORANGE}" fill-opacity=".14"/>')
    g.append(symbol(clear, clear, S, INK, PAPER, ORANGE))
    g.append(wm(INK, ORANGE, clear + S + gap, clear))
    (out / "construction.svg").write_text(svg(W, H, "\n".join(g), "Construction du logo"))
    (out / "logo-meta.json").write_text(json.dumps({
        "unite": "une case = moitié du symbole",
        "zone_protection": "1 case sur chaque côté",
        "espace_symbole_logotype": "1/2 case",
        "taille_min_ecran_px": {"horizontal": 72, "symbole": 16},
        "taille_min_impression_mm": {"horizontal": 18, "symbole": 5},
        "ratio_horizontal": round(W / H, 4),
    }, indent=2, ensure_ascii=False))
    return d, dot, x0, x1, hgt


def symbol_mono(x, y, s, ink, knock, orange, mono):
    if not mono:
        return symbol(x, y, s, ink, knock, orange)
    # en monochrome, le point devient un anneau : plein = encre, liseré = fond
    h = s/2; r = s*0.115; k = s*0.045
    return (f'<path d="M{fmt(x)} {fmt(y)}h{fmt(h)}v{fmt(h)}h{fmt(h)}v{fmt(h)}h{fmt(-h)}v{fmt(-h)}h{fmt(-h)}z" fill="{ink}"/>'
            f'<circle cx="{fmt(x+h)}" cy="{fmt(y+h)}" r="{fmt(r+k)}" fill="{knock}"/>'
            f'<circle cx="{fmt(x+h)}" cy="{fmt(y+h)}" r="{fmt(r)}" fill="{ink}"/>')


# ---------------------------------------------------------------- icône d'app
def build_app_icons():
    out = ROOT / "app-icon"
    for name, bg, ink, knock in [("sombre", INK, PAPER, INK), ("clair", PAPER, INK, PAPER)]:
        N = 1024
        s = 560
        o = (N - s) / 2
        body = (f'<rect width="{N}" height="{N}" fill="{bg}"/>'
                + _ticks(N, ink)
                + symbol(o, o, s, ink, knock, ORANGE))
        (out / f"app-icon-{name}-1024.svg").write_text(svg(N, N, body, "Icône d'application mire"))
    # favicon : symbole plein cadre, sans graduations
    body = f'<rect width="32" height="32" rx="6" fill="{INK}"/>' + symbol(6, 6, 20, PAPER, INK, ORANGE)
    (out / "favicon.svg").write_text(svg(32, 32, body, "mire"))


def _ticks(N, ink):
    """Graduations de réglet sur le bord bas de l'icône (1 mm = 1 tick)."""
    ticks = []
    step = N / 40
    for i in range(6, 35):
        long = (i % 5 == 0)
        h = 64 if long else 36
        ticks.append(f'<rect x="{fmt(i*step - 3)}" y="{fmt(N - 92 - (h-36))}" width="6" height="{h}" fill="{ink}" fill-opacity="{".5" if long else ".28"}"/>')
    return "".join(ticks)


# ---------------------------------------------------------------- motif « faux marqueurs »
def fake_marker(rng, x, y, s, ink, paper, notch=True):
    """Marqueur décoratif 6x6 (bord + 4x4). La bordure noire est volontairement
    interrompue par une encoche : aucun détecteur ArUco/AprilTag/maison ne peut
    le valider, et le motif ne publie aucun identifiant réel."""
    c = s / 6
    parts = [f'<rect x="{fmt(x)}" y="{fmt(y)}" width="{fmt(s)}" height="{fmt(s)}" fill="{ink}"/>']
    for i in range(4):
        for j in range(4):
            if rng.random() < 0.5:
                parts.append(f'<rect x="{fmt(x+(i+1)*c)}" y="{fmt(y+(j+1)*c)}" width="{fmt(c)}" height="{fmt(c)}" fill="{paper}"/>')
    if notch:
        side = rng.randrange(4); k = 1 + rng.randrange(4)
        nx, ny = [(x+k*c, y), (x+s-c, y+k*c), (x+k*c, y+s-c), (x, y+k*c)][side]
        parts.append(f'<rect x="{fmt(nx)}" y="{fmt(ny)}" width="{fmt(c)}" height="{fmt(c)}" fill="{paper}"/>')
    return "".join(parts)


def build_motif():
    out = ROOT / "motif"
    rng = random.Random(20261129)
    # trame : damier ChArUco décoratif, 12 x 8 cases, faux marqueurs dans les cases blanches
    cols, rows, case = 12, 8, 40
    m = case * 0.72
    g = [f'<rect width="{cols*case}" height="{rows*case}" fill="{WHITE}"/>']
    for r in range(rows):
        for c in range(cols):
            x, y = c*case, r*case
            if (r + c) % 2 == 0:
                g.append(f'<rect x="{x}" y="{y}" width="{case}" height="{case}" fill="{INK}"/>')
            else:
                o = (case - m)/2
                g.append(fake_marker(rng, x+o, y+o, m, INK, WHITE))
    (out / "trame-damier.svg").write_text(svg(cols*case, rows*case, "\n".join(g), "Trame damier décorative"))
    # bande : une ligne de marqueurs qui se dissout en points (usage bandeaux, packaging)
    g = [f'<rect width="960" height="80" fill="{INK}"/>']
    for i in range(24):
        x = i*40
        t = i/23
        if t < .55:
            g.append(fake_marker(rng, x+6, 12, 28, PAPER, INK) if i % 2 else f'<rect x="{x+6}" y="12" width="28" height="28" fill="{PAPER}" fill-opacity=".1"/>')
        else:
            rr = 14*(1-t) + 2
            g.append(f'<circle cx="{x+20}" cy="26" r="{fmt(rr)}" fill="{ORANGE if i == 23 else PAPER}"/>')
    # graduations
    for i in range(0, 961, 8):
        h = 14 if i % 40 == 0 else 7
        g.append(f'<rect x="{i}" y="{80-h}" width="1.5" height="{h}" fill="{PAPER}" fill-opacity=".45"/>')
    (out / "bande-mesure.svg").write_text(svg(960, 80, "\n".join(g), "Bande de mesure décorative"))
    # quelques marqueurs isolés pour les mises en page
    for k in range(6):
        body = fake_marker(rng, 0, 0, 60, INK, WHITE)
        (out / f"faux-marqueur-{k+1}.svg").write_text(svg(60, 60, body, "Marqueur décoratif"))


# ---------------------------------------------------------------- icônes
ICONS = {
    # grille 24, trait 1.75, extrémités carrées : un dessin technique, pas des pictos ronds
    "capture": '<rect x="3" y="6" width="18" height="13" rx="1.5"/><path d="M8 6l1.5-2.5h5L16 6"/><circle cx="12" cy="12.5" r="3.5"/>',
    "mire": '<rect x="3" y="3" width="18" height="18"/><path d="M3 12h18M12 3v18"/><rect x="3" y="3" width="9" height="9" fill="currentColor" stroke="none"/><rect x="12" y="12" width="9" height="9" fill="currentColor" stroke="none"/>',
    "plateau": '<ellipse cx="12" cy="14" rx="9" ry="4"/><path d="M3 14v2.5c0 2.2 4 4 9 4s9-1.8 9-4V14"/><path d="M12 4v6M9.5 6.5L12 4l2.5 2.5"/>',
    "cote": '<path d="M3 8v8M21 8v8M3 12h18"/><path d="M6 10l-3 2 3 2M18 10l3 2-3 2"/>',
    "pied-a-coulisse": '<path d="M3 4h18v4H3z"/><path d="M5 8v9l2 3V8M15 8v9l2 3V8"/><path d="M9 4v2M12 4v2M18 4v2"/>',
    "tolerance": '<path d="M12 3v18M7 7h10M7 17h10"/><path d="M9.5 12h5"/>',
    "step": '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/>',
    "stl": '<path d="M4 18L12 4l8 14z"/><path d="M8 11h8M12 4l-4 14M12 4l4 14"/>',
    "nuage": '<path d="M7 18h10.5a3.5 3.5 0 000-7 5.5 5.5 0 00-10.6-1.5A4 4 0 007 18z"/><path d="M12 15v-4M10 13l2-2 2 2"/>',
    "connecteur": '<path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 01-12 0z"/><path d="M12 17v4"/>',
    "credits": '<circle cx="9" cy="9" r="5"/><path d="M14.5 6.2A5 5 0 1117.8 15"/><path d="M9 7v4"/>',
    "lumiere": '<path d="M9 18h6M10 21h4"/><path d="M8.5 14.5A6 6 0 1115.5 14.5c-.9.7-1.5 1.7-1.5 2.5h-4c0-.8-.6-1.8-1.5-2.5z"/>',
    "bras": '<path d="M4 20h16"/><path d="M7 20V12l8-6"/><rect x="14" y="3" width="7" height="5" rx="1"/><circle cx="7" cy="12" r="1.5"/>',
    "etalonnage": '<circle cx="12" cy="12" r="8"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/><circle cx="12" cy="12" r="1.5" fill="currentColor"/>',
    "zip": '<path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4"/><path d="M10 6h2M10 9h2M10 12h2M10 15h2v3h-2z"/>',
    "serie": '<rect x="3" y="6" width="18" height="12"/><path d="M6 9v6M8.5 9v6M10 9v6M13 9v6M15.5 9v6M18 9v6"/>',
}


def build_icons():
    out = ROOT / "icons"
    sprite = ['<svg xmlns="http://www.w3.org/2000/svg" style="display:none">']
    for name, body in ICONS.items():
        full = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24" '
                f'fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="square" stroke-linejoin="miter">'
                f'<title>{name}</title>{body}</svg>\n')
        (out / f"{name}.svg").write_text(full)
        sprite.append(f'<symbol id="i-{name}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="square" stroke-linejoin="miter">{body}</symbol>')
    sprite.append("</svg>")
    (out / "sprite.svg").write_text("\n".join(sprite) + "\n")

# ---------------------------------------------------------------- kit (vue isométrique de principe)
def build_kit():
    """Vue isométrique du kit taille M (format carré) aux couleurs de la charte.
    Dessin de principe pour la charte et le packaging, pas un plan coté."""
    out = ROOT / "kit"
    rng = random.Random(7)
    A = 0.866
    L, Hw, T, D = 240, 190, 22, 160   # côté, hauteur des murs, épaisseur socle, Ø plateau
    case = 30
    ox, oy = 40, 40 + L*0.5 + Hw + 10
    GRAPH = PIECE   # coque claire « papier », faces ombrées en « piece »
    BLUE = TOK["fonctionnel"]["disque-bleu"]["$value"]

    def face(matrix, body):
        return f'<g transform="matrix({matrix})">{body}</g>'

    def checker(w, h, flip=False):
        g = [f'<rect width="{w}" height="{h}" fill="{WHITE}"/>']
        nx, ny = int(w // case), int(h // case)
        for i in range(nx):
            for j in range(ny):
                x, y = i*case, j*case
                if (i + j) % 2 == 0:
                    g.append(f'<rect x="{x}" y="{y}" width="{case}" height="{case}" fill="{INK}"/>')
                else:
                    m = case*0.72; o = (case-m)/2
                    g.append(fake_marker(rng, x+o, y+o, m, INK, WHITE))
        return "".join(g)

    g = []
    # ombre portée
    g.append(face(f"{A},.5,{A},-.5,{ox+20},{oy+12}", f'<rect width="{L}" height="{L}" fill="{TOK["color"]["pose"]["$value"]}"/>'))  # ombre franche à 45°
    # socle : faces avant (Y=0) et droite (X=L)
    g.append(face(f"{A},.5,0,-1,{ox},{oy}", f'<rect width="{L}" height="{T}" fill="{PAPER}" stroke="{INK}" stroke-width="1"/>'
                  f'<rect x="{L*0.06}" y="{T*0.4}" width="{L*0.16}" height="{T*0.2}" fill="{INK}" fill-opacity=".7"/>'))
    g.append(face(f"{A},-.5,0,-1,{ox+L*A},{oy+L*0.5}", f'<rect width="{L}" height="{T}" fill="{PIECE}" stroke="{INK}" stroke-width="1"/>'
                  f'<rect x="{L*0.5-14}" y="{T*0.25}" width="28" height="{T*0.5}" rx="3" fill="{ORANGE}"/>'))
    # plateau fixe (dessus du socle)
    zf = T
    g.append(face(f"{A},.5,{A},-.5,{ox},{oy-zf}", checker(L, L)))
    # plateau tournant : tranche puis dessus (anneau gradué + disque bleu)
    cx = cy = L/2
    r = D/2
    g.append(face(f"{A},.5,{A},-.5,{ox},{oy-zf}", f'<circle cx="{cx}" cy="{cy}" r="{r+3}" fill="{INK}"/>'))
    g.append(face(f"{A},.5,{A},-.5,{ox},{oy-zf-6}", f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{INK}"/>'))
    ticks = "".join(f'<rect x="{cx-0.6}" y="{cy-r+1}" width="1.2" height="{6 if k%5 else 9}" fill="{WHITE}" transform="rotate({k*5} {cx} {cy})"/>' for k in range(72))
    g.append(face(f"{A},.5,{A},-.5,{ox},{oy-zf-8}",
                  f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{INK}"/>{ticks}'
                  f'<circle cx="{cx}" cy="{cy}" r="{r-14}" fill="{BLUE}"/>'
                  f'<circle cx="{cx}" cy="{cy}" r="{r*0.32}" fill="{BLUE}" stroke="{WHITE}" stroke-opacity=".35"/>'))
    # murs : côté (X=0) et arrière (Y=L), intérieur vu
    wall_side = f'<g transform="translate(0 10)">{checker(L, Hw - 10)}</g><rect width="{L}" height="10" fill="{WHITE}"/>'
    g.append(face(f"{A},-.5,0,-1,{ox},{oy-zf}", f'<g transform="translate(0 {Hw}) scale(1 -1)"><g transform="translate(0 {Hw}) scale(1 -1)">{wall_side}</g></g>'))
    g.append(face(f"{A},.5,0,-1,{ox+L*A},{oy-zf-L*0.5}", f'<g transform="translate(0 {Hw}) scale(1 -1)"><g transform="translate(0 {Hw}) scale(1 -1)">{wall_side}</g></g>'))
    # chants des murs (épaisseur) en graphite, avec liseré orange au sommet
    g.append(face(f"{A},-.5,0,-1,{ox},{oy-zf}", f'<rect x="0" y="{Hw-2}" width="{L}" height="4" fill="{ORANGE}"/>'))
    g.append(face(f"{A},.5,0,-1,{ox+L*A},{oy-zf-L*0.5}", f'<rect x="0" y="{Hw-2}" width="{L}" height="4" fill="{ORANGE}"/>'))
    g.append(face(f"{A},.5,0,-1,{ox},{oy-zf}", f'<rect x="-1" y="0" width="5" height="{Hw}" fill="{PIECE}" stroke="{INK}" stroke-width=".8"/>'))
    W = ox*2 + 2*L*A
    Hh = oy + L*0.5 + 24
    (out / "kit-M-iso.svg").write_text(svg(W, Hh, "\n".join(g), "Kit taille M, vue de principe"))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    build_logos(sys.argv[1])
    build_app_icons()
    build_motif()
    build_icons()
    build_kit()
    print("OK :", ROOT)
