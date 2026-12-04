"""Boîte en mélaminé blanc 19 mm : visuel et usinage calés sur le modèle STEP de Romain (« 3 faces 600x600 »).

Le panneau est IMPRIMÉ d'un côté puis USINÉ de l'autre (Romain, 2026-12-04) : les fichiers de visuel sont vus côté
imprimé, les fichiers de trait de coupe sont vus côté usinage, c'est-à-dire panneau retourné gauche-droite
(x -> largeur - x). Les deux ont le même rectangle de panneau : on cale sur ses coins.

Pièces (repère du STEP, mm ; V = partie visible de chaque face, 600 dans le STEP) :
  - dessous : X 19..19+V, Y 0..V, Z 0..19 ; face imprimée = dessus, V × V, entièrement visible ;
  - mur de côté (à gauche) : X 0..19, Y 0..V, Z 0..V+19 ; face imprimée X = 19, V × (V+19) ; 19 mm du bas cachés ;
  - mur arrière : X 0..V+19, Y V..V+19, Z 0..V+19 ; face imprimée Y = V, (V+19) × (V+19) ; 19 mm du bas et de
    gauche cachés.
Chaque face reçoit le dessin V × V (bandes de 70 mm, carré intérieur V - 140) sur sa partie visible ; les bandes
continuent sur les parties cachées et sur BORD_PERDU mm de bord perdu (onglets à 45° jusqu'au bout).

Cabineo X : relevés dans le STEP (cabineo_step600.json) : poches des boîtiers sur la face arrière du dessous
(chants gauche et arrière) et du mur de côté (chant arrière), aux profondeurs 2,1 et 13,1 mm ; trous Ø 5
traversants dans le bas du mur de côté ; trous Ø 5 dans les bandes cachées du mur arrière (borgnes de 12 mm côté
imprimé dans le STEP : ici traversants, puisque tout s'usine par l'arrière ; ils restent cachés à l'intérieur).
Si V change, les Cabineo restent à 80 mm des extrémités de chaque jonction (comme dans le STEP).

Repère de la boîte (boite_melamine.json) : origine au centre du dessus du dessous, X droite, Y fond, Z haut :
X = X_step - 19 - V/2, Y = Y_step - V/2, Z = Z_step - 19.
"""
import json
import sys
from pathlib import Path

from reportlab.lib.colors import CMYKColor, CMYKColorSep

from boite_pvc import FACES_MUR, IDS
from dxf_canvas import CanvasDXF
from feuilles_orientation import COUL, FACES_IMPRIMEES, FORMATS, TEINTE_BANDE, M, CanvasCMJN, page, polygone

ICI = Path(__file__).parent
V = float(sys.argv[1]) if len(sys.argv) > 1 else 600.0     # partie visible de chaque face (mm)
SORTIE = ICI / f"melamine_{V:.0f}"
E = 19.0                         # épaisseur du mélaminé
BORD_PERDU = 20.0                # demande de Romain
MARGE = 30.0                     # du bord du panneau à imprimer aux faces
ECART = 60.0                     # entre deux faces (2 × 20 de bord perdu + 20 libres)
COUPE = CMYKColorSep(0, 1, 1, 0, spotName="CutContour")
# usinages relevés dans le STEP de Romain à la bonne taille s'il existe (cabineo_step<V>.json), sinon dans celui de
# 600 en décalant ce qui dépasse le milieu des jonctions
_CAB_V = ICI / f"cabineo_step{V:.0f}.json"
CAB = json.loads((_CAB_V if _CAB_V.exists() else ICI / "cabineo_step600.json").read_text())["pieces"]
CAB_DECALE = not _CAB_V.exists()


def format_v(v):
    """Mise en page « 60cm » (bandes 70, repères 50, réglets) pour une face visible de v × v."""
    F = dict(FORMATS["60cm"])
    z = v - 140
    F.update({"W": v, "H": v, "cx": v / 2, "cy": v / 2, "zone": z,
              "marques": [(10, v - 60), (v - 60, v - 60), (10, 10), (v - 60, 10)],
              "regles": [(70, 6, z, False, 1), (70, v - 6, z, False, -1), (6, 70, z, True, 1), (v - 6, 70, z, True, -1)]})
    return F


F = format_v(V)
PIECES = [
    {"nom": "mur de côté (gauche)", "quoi": ("mur", "gauche"), "cache": (0, 0, E, 0),
     "step": f"X 0..19, Y 0..{V:g}, Z 0..{V + E:g} ; face X = 19 ; u = Y, v = Z - 19"},
    {"nom": "dessous", "quoi": ("dessous", "recto"), "cache": (0, 0, 0, 0),
     "step": f"X 19..{V + E:g}, Y 0..{V:g}, Z 0..19 ; face Z = 19 ; u = X - 19, v = Y"},
    {"nom": "mur arrière", "quoi": ("mur", "arriere"), "cache": (E, 0, E, 0),
     "step": f"X 0..{V + E:g}, Y {V:g}..{V + E:g}, Z 0..{V + E:g} ; face Y = {V:g} ; u = X - 19, v = Z - 19"},
]


def boite(quoi, u, v):
    """(u, v) du dessin visible -> repère de la boîte."""
    if quoi == ("dessous", "recto"):
        return [u - V / 2, v - V / 2, 0.0]
    if quoi == ("mur", "gauche"):
        return [-V / 2, u - V / 2, v]
    if quoi == ("mur", "arriere"):
        return [u - V / 2, V / 2, v]
    raise ValueError(quoi)


def placer():
    x = MARGE
    for p in PIECES:
        g, d, b, h = p["cache"]
        p["face"] = (x, MARGE, V + g + d, V + b + h)          # contour de la face imprimée (= découpe)
        p["dessin"] = (x + g, MARGE + b)                      # coin bas-gauche du dessin visible
        x += V + g + d + ECART
    return x - ECART + MARGE, MARGE + max(p["face"][3] for p in PIECES) + MARGE


def bandes_prolongees(c, p, pose):
    """Bandes prolongées sous le dessin jusqu'au bord perdu, partie cachée comprise. Dans chaque coin, la diagonale
    à 45° du dessin continue tout droit ; quand les deux bandes ne débordent pas autant, le reste du coin va à
    celle qui déborde le plus."""
    h, b = F["zone"] / 2, F["bande"]
    g, d, bas, haut = p["cache"]
    ext = {"g": g + BORD_PERDU, "d": d + BORD_PERDU, "b": bas + BORD_PERDU, "h": haut + BORD_PERDU}
    k = h + b

    def coin(sx, sy):
        ex, ey = ext["g" if sx < 0 else "d"], ext["b" if sy < 0 else "h"]
        t = min(ex, ey)
        D = (sx * (k + t), sy * (k + t))
        Q = (sx * (k + ex), sy * (k + ey))
        return D, Q, ("x" if ex > ey else "y" if ey > ex else None)

    def pts_h(sy):          # bande du bas (sy = -1) ou du haut (sy = 1)
        Dl, Ql, ol = coin(-1, sy)
        Dr, Qr, orr = coin(1, sy)
        return ([(-h, sy * h), (h, sy * h), (k, sy * k), Dr] + ([Qr] if orr == "y" else [])
                + ([Ql] if ol == "y" else []) + [Dl, (-k, sy * k)])

    def pts_v(sx):          # bande de gauche (sx = -1) ou de droite (sx = 1)
        Db, Qb, ob = coin(sx, -1)
        Dh, Qh, oh = coin(sx, 1)
        return ([(sx * h, -h), (sx * h, h), (sx * k, k), Dh] + ([Qh] if oh == "x" else [])
                + ([Qb] if ob == "x" else []) + [Db, (sx * k, -k)])

    x0, y0 = p["dessin"]
    c.saveState()
    c.translate(M(x0 + F["cx"]), M(y0 + F["cy"]))
    for place, pts in {"devant": pts_h(-1), "fond": pts_h(1), "gauche": pts_v(-1), "droite": pts_v(1)}.items():
        polygone(c, pts, COUL[pose[place]], TEINTE_BANDE)
    c.restoreState()


def dessiner(c, p):
    genre, cote = p["quoi"]
    pose = FACES_IMPRIMEES[cote] if genre == "dessous" else FACES_MUR[cote]
    bandes_prolongees(c, p, pose)
    x0, y0 = p["dessin"]
    c.saveState()
    c.translate(M(x0), M(y0))
    d = page(c, F, cote, fin=False) if genre == "dessous" else page(c, F, cote, pose=pose, ids=IDS[cote], fin=False)
    c.restoreState()
    return d


def cabineo(p):
    """Usinages d'une pièce, dans le repère de sa face imprimée : [(calque, [(u, v), ...], fermé)]."""
    nom = p["nom"]
    s = V - 600.0 if CAB_DECALE else 0.0
    # les jonctions du STEP 600 ont un Cabineo à 80 mm de chaque bout : on décale ce qui est au-delà du milieu
    dx = 19.0 if p["quoi"] == ("mur", "arriere") else 0.0

    def dep(u, v):
        return (u + s if u - dx > 300 else u, v + s if v - (19.0 if p["cache"][2] else 0.0) > 300 else v)

    out = []
    for a in CAB[nom]["aretes"]:
        prof = abs(a["prof"])
        calque = "CABINEO_OUVERTURE" if prof == 0 else f"CABINEO_PROF_{prof:.1f}".replace(".", "_")
        out.append((calque, [dep(*q) for q in a["pts"]], False))
    for u, v in CAB[nom]["trous_d5"]:
        out.append(("PERCAGE_D5_TRAVERSANT", ("cercle", dep(u, v), 2.5), True))
    return out


def main():
    SORTIE.mkdir(exist_ok=True)
    W, H = placer()
    # --- visuel, côté imprimé : PDF (CMJN) et DXF ---
    pages = {}
    c = CanvasCMJN(str(SORTIE / "visuel.pdf"), pagesize=(M(W), M(H)))
    c.setTitle(f"Boîte mélaminé {V:g} - visuel (côté imprimé) - panneau {W:.0f} x {H:.0f}")
    for p in PIECES:
        pages[p["nom"]] = dessiner(c, p)
    c.showPage()
    c.save()
    cd = CanvasDXF("VISUEL")
    for p in PIECES:
        dessiner(cd, p)
    cd.doc.layers.add("PANNEAU", color=8)
    cd.msp.add_lwpolyline([(0, 0), (W, 0), (W, H), (0, H)], close=True, dxfattribs={"layer": "PANNEAU"})
    cd.saveas(SORTIE / "visuel.dxf")

    # --- trait de coupe + Cabineo, côté usinage (panneau retourné gauche-droite) : DXF et PDF ---
    X = lambda x: W - x
    import ezdxf
    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.MM
    msp = doc.modelspace()
    couleurs = {"DECOUPE": 1, "CABINEO_OUVERTURE": 3, "CABINEO_PROF_2_1": 4, "CABINEO_PROF_13_1": 5,
                "PERCAGE_D5_TRAVERSANT": 6, "PANNEAU": 8}
    for n, col in couleurs.items():
        doc.layers.add(n, color=col)
    elements = []
    for p in PIECES:
        x, y, w, h = p["face"]
        elements.append(("DECOUPE", [(x, y), (x + w, y), (x + w, y + h), (x, y + h)], True))
        for calque, geo, ferme in cabineo(p):
            if geo[0] == "cercle":
                (u, v), r = geo[1], geo[2]
                elements.append((calque, ("cercle", (x + u, y + v), r), True))
            else:
                elements.append((calque, [(x + u, y + v) for u, v in geo], ferme))
    elements.append(("PANNEAU", [(0, 0), (W, 0), (W, H), (0, H)], True))
    for calque, geo, ferme in elements:
        if geo[0] == "cercle":
            msp.add_circle((X(geo[1][0]), geo[1][1]), geo[2], dxfattribs={"layer": calque})
        else:
            msp.add_lwpolyline([(X(a), b) for a, b in geo], close=ferme, dxfattribs={"layer": calque})
    doc.saveas(SORTIE / "trait_coupe.dxf")

    rvb = {"DECOUPE": COUPE, "CABINEO_OUVERTURE": CMYKColor(1, 0, 1, 0), "CABINEO_PROF_2_1": CMYKColor(1, 0, 0, 0),
           "CABINEO_PROF_13_1": CMYKColor(1, 1, 0, 0), "PERCAGE_D5_TRAVERSANT": CMYKColor(0, 1, 0, 0),
           "PANNEAU": CMYKColor(0, 0, 0, 0.4)}
    c = CanvasCMJN(str(SORTIE / "trait_coupe.pdf"), pagesize=(M(W), M(H)))
    c.setTitle(f"Boîte mélaminé {V:g} - trait de coupe et Cabineo (côté usinage, panneau retourné) - {W:.0f} x {H:.0f}")
    for calque, geo, ferme in elements:
        c.setStrokeColor(rvb[calque])
        c.setLineWidth(0.5)
        if geo[0] == "cercle":
            c.circle(M(X(geo[1][0])), M(geo[1][1]), M(geo[2]), stroke=1, fill=0)
        else:
            pth = c.beginPath()
            pth.moveTo(M(X(geo[0][0])), M(geo[0][1]))
            for a, b in geo[1:]:
                pth.lineTo(M(X(a)), M(b))
            if ferme:
                pth.close()
            c.drawPath(pth, stroke=1, fill=0)
    c.showPage()
    c.save()

    # --- repères dans le repère de la boîte ---
    desc = {"schema": "photo-to-cad/reference-box@1", "id": f"boite-melamine-{V:g}", "units": "mm",
            "dictionary": "DICT_5X5_100", "material": "mélaminé blanc 19 mm, Cabineo X",
            "frame": "origine au centre du dessus du dessous ; X vers la droite, Y vers le fond, Z vers le haut ; "
                     f"= repère du STEP décalé de ({-19 - V / 2:g}, {-V / 2:g}, -19)",
            "face_colors": COUL, "visible_face_mm": V, "grid_mm": 10, "object_zone_mm": F["zone"],
            "print_panel_mm": [round(W, 1), round(H, 1)], "panels": {}}
    for p in PIECES:
        marqueurs = []
        for m in pages[p["nom"]]["markers"]:
            coins = [(x + F["cx"], y + F["cy"]) for x, y, _ in m["corners_mm"]]
            cu = ((coins[0][0] + coins[1][0]) / 2, (coins[0][1] + coins[3][1]) / 2)
            marqueurs.append({"id": m["id"], "size_mm": m["size_mm"],
                              "corners_mm": [[round(a, 2) for a in boite(p["quoi"], *q)] for q in coins],
                              "center_mm": [round(a, 2) for a in boite(p["quoi"], *cu)]})
        desc["panels"][p["nom"]] = {"step": p["step"], "printed_face_on_panel_mm": [round(v, 1) for v in p["face"]],
                                    "faces": pages[p["nom"]]["faces"], "markers": marqueurs}
    (SORTIE / "boite_melamine.json").write_text(json.dumps(desc, indent=2, ensure_ascii=False))
    print(f"V = {V:g} : panneau à imprimer {W:.0f} x {H:.0f}", [(p["nom"], p["face"][2:]) for p in PIECES])


if __name__ == "__main__":
    main()
