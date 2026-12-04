"""Module lumière : modèle CadQuery, fichiers de sources et contrôle d'éblouissement.

Usage :
  python cadquery/lumiere.py              # STEP (pièces + assemblage avec la boîte) et sources/*.json
  python cadquery/lumiere.py --verif      # tableau : spots visibles dans l'image / dans l'axe de la caméra

Le modèle s'appuie sur hardware/turntable et se calcule pour les trois tailles (S, M, L) :
  python cadquery/lumiere.py --verif --taille S
"""
import argparse
import json
import math
import os
import sys

import cadquery as cq

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(os.path.dirname(ROOT), "turntable", "cadquery"))
import params_lumiere as L  # noqa: E402
import model as M  # noqa: E402  (modèle de la boîte et du bras)

T = L.T


# ---------- primitives ----------
box = M.box
box_span = M.box_span
zcyl = M.zcyl
union_all = M.union_all


def cyl_axe(d, h, base, axe):
    """Cylindre de diamètre d, de longueur h, partant de base dans la direction axe."""
    return cq.Workplane("XY").add(cq.Solid.makeCylinder(d / 2, h, cq.Vector(*base), cq.Vector(*axe)))


# ---------- corniches ----------
def _corniche_profil_x(x0, x1, y_mur_int, sens):
    """Corniche le long de X, posée sur un mur dont la face intérieure est en y_mur_int ; sens = +1 vers l'intérieur."""
    wt, t, h, p = L.WALL_TOP, L.CORN_T, L.CORN_H, L.CORN_P
    ye = y_mur_int - sens * T.PANEL_T          # face extérieure du mur
    yi = y_mur_int + sens * p                  # bord intérieur du surplomb

    def span_y(a, b):
        return min(a, b), max(a, b)

    parts = []
    y0, y1 = span_y(ye - sens * t, yi)
    parts.append(box_span(x0, x1, y0, y1, wt + h - t, wt + h))                 # capot
    y0, y1 = span_y(ye - sens * t, ye)
    parts.append(box_span(x0, x1, y0, y1, wt - 18, wt + h))                    # agrafe extérieure
    y0, y1 = span_y(y_mur_int, y_mur_int + sens * t)
    parts.append(box_span(x0, x1, y0, y1, wt - 8, wt + 2))                     # agrafe intérieure
    y0, y1 = span_y(yi - sens * t, yi)
    parts.append(box_span(x0, x1, y0, y1, wt - 10, wt + h))                    # lèvre anti-éblouissement
    return union_all(parts)


def corniche_cote():
    x0 = L.X_BACK + L.CORN_P + 1
    return _corniche_profil_x(x0, -L.X_BACK, L.Y_SIDE, +1)


def corniche_arriere():
    # même profil, construit le long de X puis tourné de 90° autour de Z pour suivre le mur arrière
    c = _corniche_profil_x(L.Y_SIDE - T.PANEL_T, -L.Y_SIDE, -L.X_BACK, -1)
    # dans ce repère provisoire, x joue le rôle de y et y le rôle de -x
    return c.rotate((0, 0, 0), (0, 0, 1), 90)


def diffuseur_arriere():
    """Plaque opale sous le surplomb + ruban COB sur la face inférieure du capot."""
    x0, x1 = L.X_BACK + 1, L.X_BACK + L.CORN_P - L.CORN_T - 1
    opale = box_span(x0, x1, L.Y_SIDE + 2, -L.Y_SIDE - 2, L.WALL_TOP + 1, L.WALL_TOP + 3)
    for s in L.sources():
        if s["support"] == "corniche_arriere" and s["type"] == "spot":
            opale = opale.cut(zcyl(L.SPOT_D + 2, L.WALL_TOP, 4, x=s["pos"][0], y=s["pos"][1]))
    return opale


def diffuseur_cote():
    y0, y1 = L.Y_SIDE + 1, L.Y_SIDE + L.CORN_P - L.CORN_T - 1
    opale = box_span(L.X_BACK + L.CORN_P + 2, -L.X_BACK - 2, y0, y1, L.WALL_TOP + 1, L.WALL_TOP + 3)
    for s in L.sources():
        if s["support"] == "corniche_cote" and s["type"] == "spot":
            opale = opale.cut(zcyl(L.SPOT_D + 2, L.WALL_TOP, 4, x=s["pos"][0], y=s["pos"][1]))
    return opale


def rubans_cob():
    zt = L.WALL_TOP + L.CORN_H - L.CORN_T
    a = box_span(L.X_BACK + 4, L.X_BACK + 12, L.Y_SIDE + 10, -L.Y_SIDE - 10, zt - 2, zt)
    b = box_span(L.X_BACK + L.CORN_P + 10, -L.X_BACK - 10, L.Y_SIDE + 4, L.Y_SIDE + 12, zt - 2, zt)
    return a.union(b)


# ---------- spots, mât, palets ----------
def spot(s):
    """Étoile LED + dissipateur + pare-soleil : cylindre dont la face avant est la LED."""
    ax = s["axe"]
    p = s["pos"]
    back = tuple(p[i] - ax[i] * L.SPOT_L for i in range(3))
    corps = cyl_axe(L.SPOT_D, L.SPOT_L - 8, back, ax)
    base_ps = tuple(p[i] - ax[i] * 8 for i in range(3))
    pare_soleil = cyl_axe(L.SPOT_D + 4, 10, base_ps, ax).cut(cyl_axe(L.SPOT_D, 12, tuple(base_ps[i] - ax[i] for i in range(3)), ax))
    return corps.union(pare_soleil)


def spots():
    return union_all([spot(s) for s in L.sources() if s["type"] == "spot"])


def leds():
    """Pastilles émettrices (jaune) pour les rendus."""
    out = []
    for s in L.sources():
        if s["type"] != "spot":
            continue
        p, ax = s["pos"], s["axe"]
        out.append(cyl_axe(10, 1.2, tuple(p[i] - ax[i] * 1.5 for i in range(3)), ax))
    return union_all(out)


def mat():
    tige = zcyl(L.MAT_D, T.SOCLE_H, L.MAT_TOP - T.SOCLE_H, x=L.MAT_X, y=L.MAT_Y)
    # Équerre posée sur le dessus du socle, dans la marge hors boîte, vissée dans les deux inserts M4
    # du socle en (x_mât - 10, y_mât) et (x_mât, y_mât - 10) ; fût de serrage Ø 18 autour du tube.
    cx, cy, z0 = L.MAT_X, L.MAT_Y, T.SOCLE_H
    bras_x = box_span(cx - 15, T.SOCLE_X / 2, cy - 5, T.SOCLE_Y / 2, z0, z0 + 4)
    bras_y = box_span(cx - 5, T.SOCLE_X / 2, cy - 15, T.SOCLE_Y / 2, z0, z0 + 4)
    pied = bras_x.union(bras_y)
    for x, y in ((cx - 10, cy), (cx, cy - 10)):
        pied = pied.cut(zcyl(4.5, z0 - 1, 6, x=x, y=y))
    collier = zcyl(18, z0, 20, x=cx, y=cy).cut(zcyl(L.MAT_D, z0 - 1, 22, x=cx, y=cy))
    supports = []
    for s in L.sources():
        if s["support"] == "mat":
            z = s["pos"][2]
            supports.append(box_span(L.MAT_X - 9, L.MAT_X + 5, L.MAT_Y - 9, L.MAT_Y + 5, z - 14, z - 8))
    return union_all([tige, pied, collier] + supports)


def palets():
    out = []
    for s in L.sources():
        if s["support"] == "palet":
            x, y, _ = s["pos"]
            # palet centré un peu derrière la LED, le long de l'axe
            ax = s["axe"]
            cx, cy = x - ax[0] * 8, y - ax[1] * 8
            out.append(zcyl(L.PALET_D, L.FLOOR_TOP, L.PALET_H, x=cx, y=cy))
    return union_all(out)


def bandeau_bras_a_zero():
    s = [s for s in L.sources() if s["id"] == "D3"][0]
    x, _, z = s["pos"]
    return box_span(x, x + 8, -L.D3_W / 2, L.D3_W / 2, z - L.D3_H / 2, z + L.D3_H / 2)


def carte_lumiere():
    c = L.CARTE
    return box(c["sx"], c["sy"], c["sz"], c["cx"], c["cy"], T.WALL + c["sz"] / 2 + 1)


ORANGE = (0.95, 0.55, 0.15)
PIECES = {
    "corniche_arriere": (corniche_arriere, (0.82, 0.83, 0.86)),
    "corniche_cote": (corniche_cote, (0.82, 0.83, 0.86)),
    "diffuseur_arriere": (diffuseur_arriere, (0.98, 0.97, 0.9)),
    "diffuseur_cote": (diffuseur_cote, (0.98, 0.97, 0.9)),
    "rubans_cob": (rubans_cob, (1.0, 0.85, 0.3)),
    "spots": (spots, (0.25, 0.25, 0.28)),
    "leds": (leds, (1.0, 0.9, 0.2)),
    "mat": (mat, (0.55, 0.57, 0.6)),
    "palets_rasants": (palets, (0.25, 0.25, 0.28)),
    "carte_lumiere": (carte_lumiere, (0.1, 0.35, 0.7)),
}
PIECES_BRAS = {"bandeau_bras": (bandeau_bras_a_zero, (1.0, 0.85, 0.3))}


def build(elevation=T.ELEVATION_DEG, accessoire="magsafe", avec_scanner=True):
    shapes = M.build(elevation, accessoire) if avec_scanner else {}
    for name, (fn, color) in PIECES.items():
        shapes[name] = (fn(), color)
    for name, (fn, color) in PIECES_BRAS.items():
        shapes[name] = (M.pose_bras(fn(), elevation), color)
    return shapes


# ---------- fichiers de sources (repère boîte) ----------
def set_size(taille):
    """Taille courante pour le module lumière et pour le modèle de la boîte."""
    L.select(taille)
    M.set_size(taille)


def fichier_sources(taille="M"):
    set_size(taille)
    srcs = []
    for s in L.sources():
        pb = L.cao_vers_boite(s["pos"])
        e = {
            "id": s["id"],
            "type": s["type"],
            "rangee": s["rangee"],
            "support": s["support"],
            "position_mm": list(pb) if s["support"] != "bras" else None,
            "axe": list(L.dir_cao_vers_boite(s["axe"])) if s["support"] != "bras" else None,
        }
        if s["type"] == "spot":
            e.update({
                "led": "3535 IRC 95, 5000 K, étoile 20 mm",
                "demi_angle_deg": s["demi_angle"],
                "profil": {"modele": "cos_n", "n": 1.0},
                "niveaux": {"500": "350 mA", "1000": "700 mA"},
            })
        else:
            e.update({"led": "ruban COB IRC 95, 5000 K", "longueur_mm": round(s.get("longueur", 0), 1),
                      "niveaux": "0 à 1000, variation analogique"})
        if s["support"] == "bras":
            x, _, z = s["pos"]
            e["position_bras_mm"] = {"radial_mm": round(x, 1), "sous_axe_mm": round(T.PIVOT_Z - z, 1),
                                     "note": "position à 0° dans le repère du bras ; la position réelle suit l'angle mesuré du bras"}
        srcs.append(e)
    return {
        "format": "photo-to-cad/lumiere-sources@1",
        "taille": taille,
        "repere": "boite : origine coin intérieur avant-gauche du fond, X droite, Y arrière, Z haut (mm)",
        "boite_mm": [T.FLOOR_X, T.FLOOR_Y, T.WALL_H],
        "statut": "nominal CAO, à remplacer par la calibration de chaque appareil",
        "sources": srcs,
    }


def export():
    """STEP par taille dans step/<taille>/ et sources/sources_<taille>.json."""
    src_dir = os.path.join(ROOT, "sources")
    os.makedirs(src_dir, exist_ok=True)
    for f in os.listdir(os.path.join(ROOT, "step")) if os.path.isdir(os.path.join(ROOT, "step")) else []:
        if f.endswith(".step"):
            os.remove(os.path.join(ROOT, "step", f))      # ancienne arborescence à plat
    for t in ("S", "M", "L"):
        with open(os.path.join(src_dir, "sources_%s.json" % t), "w", encoding="utf-8") as f:
            json.dump(fichier_sources(t), f, ensure_ascii=False, indent=2)
            f.write("\n")
        set_size(t)
        step_dir = os.path.join(ROOT, "step", t)
        os.makedirs(step_dir, exist_ok=True)
        for f in os.listdir(step_dir):
            if f.endswith(".step"):
                os.remove(os.path.join(step_dir, f))
        assy = cq.Assembly(name="scanner_module_lumiere_%s" % t)
        for name, (wp, color) in build().items():
            assy.add(wp, name=name, color=cq.Color(*color))
        assy.export(os.path.join(step_dir, "assemblage_lumiere_el%02d.step" % int(T.ELEVATION_DEG)))
        for name, (fn, _) in {**PIECES, **PIECES_BRAS}.items():
            if name in ("leds", "rubans_cob"):
                continue
            cq.exporters.export(fn(), os.path.join(step_dir, name + ".step"))
    set_size("M")


# ---------- contrôle : spots dans l'image et éblouissement ----------
FOV_H, FOV_V = 67.0, 53.0   # objectif principal 26 mm équivalent, image 4:3 en paysage


def camera(el):
    e = math.radians(el)
    pos = (T.ARM_R * math.cos(e), 0.0, T.PIVOT_Z + T.ARM_R * math.sin(e))
    vue = (-math.cos(e), 0.0, -math.sin(e))
    haut = (-math.sin(e), 0.0, math.cos(e))
    return pos, vue, haut


def _dot(a, b):
    return sum(a[i] * b[i] for i in range(3))


def cache_par_levre(s, c):
    """Vrai si la lèvre de la corniche masque la LED vue depuis la caméra c."""
    p = s["pos"]
    if s["support"] == "corniche_arriere":
        i, plan = 0, L.X_BACK + L.CORN_P
    elif s["support"] == "corniche_cote":
        i, plan = 1, L.Y_SIDE + L.CORN_P
    else:
        return False
    if (c[i] - plan) * (p[i] - plan) >= 0:
        return False
    t = (plan - c[i]) / (p[i] - c[i])
    z = c[2] + t * (p[2] - c[2])
    return L.WALL_TOP - 10 <= z <= L.WALL_TOP + L.CORN_H


def verif(elevations=(0, 15, 30, 45, 60, 75, 90)):
    """Pour chaque spot et chaque élévation : la LED est-elle dans l'image ? la caméra est-elle dans le faisceau ?"""
    lignes = []
    for s in L.sources():
        if s["type"] != "spot":
            continue
        row = [s["id"]]
        for el in elevations:
            c, vue, haut = camera(el)
            d = [s["pos"][i] - c[i] for i in range(3)]
            n = math.sqrt(_dot(d, d))
            d = [x / n for x in d]
            droite = (vue[1] * haut[2] - vue[2] * haut[1], vue[2] * haut[0] - vue[0] * haut[2], vue[0] * haut[1] - vue[1] * haut[0])
            fwd = _dot(d, vue)
            ah = math.degrees(math.atan2(_dot(d, droite), fwd))
            av = math.degrees(math.atan2(_dot(d, haut), fwd))
            dans_image = fwd > 0 and abs(ah) < FOV_H / 2 and abs(av) < FOV_V / 2 and not cache_par_levre(s, c)
            # angle entre l'axe du spot et la direction spot -> caméra
            ang = math.degrees(math.acos(max(-1, min(1, -_dot(d, s["axe"])))))
            ebloui = ang < s["demi_angle"]
            row.append(("image" if dans_image else "-") + ("/FAISCEAU" if ebloui else "") + " %d°" % round(ang))
        lignes.append(row)
    return elevations, lignes


def geometrie():
    """Élévation et azimut de chaque spot vu de la cible (azimut 0 = côté caméra +X, sens trigonométrique vu du dessus)."""
    out = []
    for s in L.sources():
        if s["type"] != "spot":
            continue
        cible = L.CIBLE if s["rangee"] == "haute" else (0.0, 0.0, T.PLATTER_TOP_Z)
        d = [s["pos"][i] - cible[i] for i in range(3)]
        r = math.sqrt(_dot(d, d))
        el = math.degrees(math.asin(d[2] / r))
        az = math.degrees(math.atan2(d[1], d[0]))
        out.append((s["id"], s["rangee"], L.cao_vers_boite(s["pos"]), round(r), round(el), round(az)))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--verif", action="store_true")
    ap.add_argument("--taille", choices=["S", "M", "L"], default="M")
    a = ap.parse_args()
    if a.verif:
        set_size(a.taille)
        print("| Spot | rangée | position boîte (mm) | distance à la cible | élévation | azimut |")
        print("| --- | --- | --- | --- | --- | --- |")
        for g in geometrie():
            print("| %s | %s | %s | %d mm | %d° | %d° |" % (g[0], g[1], "(%.0f, %.0f, %.0f)" % g[2], g[3], g[4], g[5]))
        print()
        els, lignes = verif()
        print("| Spot | " + " | ".join("bras %d°" % e for e in els) + " |")
        print("| --- |" + " --- |" * len(els))
        for r in lignes:
            print("| " + " | ".join(r) + " |")
    else:
        export()
        print("ok")
