"""Boîte en mélaminé blanc 19 mm, 600 × 600 : visuel calé sur le modèle STEP de Romain (« 3 faces 600x600 », 2026-12-04).

Pièces du STEP (repère du STEP, mm) :
  - dessous : X 19..619, Y 0..600, Z 0..19 ; face imprimée = dessus (Z = 19), 600 × 600, entièrement visible ;
  - mur de côté (à gauche) : X 0..19, Y 0..600, Z 0..619 ; face imprimée X = 19, 600 × 619 ; les 19 mm du bas sont
    cachés par le chant du dessous ;
  - mur arrière : X 0..619, Y 600..619, Z 0..619 ; face imprimée Y = 600, 619 × 619 ; les 19 mm du bas (chant du
    dessous) et de gauche (bout du mur de côté) sont cachés.
Chaque face reçoit le même dessin de 600 × 600 (format « 60cm ») sur sa partie visible ; les bandes de couleur
continuent sur les parties cachées et sur BORD_PERDU mm de bord perdu.

Repère de la boîte (boite_melamine_60cm.json) : origine au centre du dessus du dessous, X droite, Y fond, Z haut :
X = X_step - 319, Y = Y_step - 300, Z = Z_step - 19.

Sortie (dossier melamine_60cm/), toutes calées sur le même repère (origine coin bas-gauche du panneau à imprimer,
face imprimée vers le haut, mm) :
  impression_visuel.pdf (CMJN), impression_trait_coupe.pdf (CutContour) et trait_coupe.dxf (contours des 3 faces) ;
  boite_melamine_60cm.json : marqueurs dans le repère de la boîte ; apercu.png.
"""
import json
from pathlib import Path

from reportlab.lib.colors import CMYKColorSep

from boite_pvc import FACES_MUR, IDS
from feuilles_orientation import COUL, FACES_IMPRIMEES, FORMATS, TEINTE_BANDE, M, CanvasCMJN, page, polygone

ICI = Path(__file__).parent
SORTIE = ICI / "melamine_60cm"
F = FORMATS["60cm"]
L = F["W"]                       # 600 : partie visible de chaque face
E = 19.0                         # épaisseur du mélaminé
BORD_PERDU = 20.0                # demande de Romain
MARGE = 30.0                     # du bord du panneau à imprimer aux faces
ECART = 60.0                     # entre deux faces (2 × 20 de bord perdu + 20 libres)
COUPE = CMYKColorSep(0, 1, 1, 0, spotName="CutContour")

# (nom, page, parties cachées (gauche, droite, bas, haut), position du dessin visible sur la face, face -> boîte)
PIECES = [
    {"nom": "mur de côté (gauche)", "quoi": ("mur", "gauche"), "cache": (0, 0, E, 0),
     "step": "X 0..19, Y 0..600, Z 0..619 ; face X = 19 ; u = Y, v = Z - 19"},
    {"nom": "dessous", "quoi": ("dessous", "recto"), "cache": (0, 0, 0, 0),
     "step": "X 19..619, Y 0..600, Z 0..19 ; face Z = 19 ; u = X - 19, v = Y"},
    {"nom": "mur arrière", "quoi": ("mur", "arriere"), "cache": (E, 0, E, 0),
     "step": "X 0..619, Y 600..619, Z 0..619 ; face Y = 600 ; u = X - 19, v = Z - 19"},
]


def boite(quoi, u, v):
    """(u, v) du dessin visible -> repère de la boîte."""
    if quoi == ("dessous", "recto"):
        return [u - L / 2, v - L / 2, 0.0]
    if quoi == ("mur", "gauche"):
        return [-L / 2, u - L / 2, v]
    if quoi == ("mur", "arriere"):
        return [u - L / 2, L / 2, v]
    raise ValueError(quoi)


def placer():
    x = MARGE
    for p in PIECES:
        g, d, b, h = p["cache"]
        p["face"] = (x, MARGE, L + g + d, L + b + h)          # contour de la face imprimée (= trait de coupe)
        p["dessin"] = (x + g, MARGE + b)                      # coin bas-gauche du dessin visible
        x += L + g + d + ECART
    return x - ECART + MARGE, MARGE + max(p["face"][3] for p in PIECES) + MARGE


def dessiner(c, p):
    genre, cote = p["quoi"]
    pose = FACES_IMPRIMEES[cote] if genre == "dessous" else FACES_MUR[cote]
    g, d, b, ht = p["cache"]
    og, od, ob, oh = [F["bande"] + s + BORD_PERDU for s in (g, d, b, ht)]
    h = F["zone"] / 2
    x0, y0 = p["dessin"]
    c.saveState()                                             # bandes prolongées sous le dessin (onglets compris)
    c.translate(M(x0 + F["cx"]), M(y0 + F["cy"]))
    for place, pts in {
        "devant": [(-h, -h), (h, -h), (h + od, -h - ob), (-h - og, -h - ob)],
        "fond": [(-h, h), (h, h), (h + od, h + oh), (-h - og, h + oh)],
        "gauche": [(-h, -h), (-h, h), (-h - og, h + oh), (-h - og, -h - ob)],
        "droite": [(h, -h), (h, h), (h + od, h + oh), (h + od, -h - ob)],
    }.items():
        polygone(c, pts, COUL[pose[place]], TEINTE_BANDE)
    c.restoreState()
    c.saveState()
    c.translate(M(x0), M(y0))
    if genre == "dessous":
        d = page(c, F, cote, fin=False)
    else:
        d = page(c, F, cote, pose=pose, ids=IDS[cote], fin=False)
    c.restoreState()
    return d


def main():
    SORTIE.mkdir(exist_ok=True)
    W, H = placer()
    pages = {}
    c = CanvasCMJN(str(SORTIE / "impression_visuel.pdf"), pagesize=(M(W), M(H)))
    c.setTitle(f"Boîte mélaminé 600 - visuel - panneau {W:.0f} x {H:.0f}")
    for p in PIECES:
        pages[p["nom"]] = dessiner(c, p)
    c.showPage()
    c.save()
    c = CanvasCMJN(str(SORTIE / "impression_trait_coupe.pdf"), pagesize=(M(W), M(H)))
    c.setTitle(f"Boîte mélaminé 600 - trait de coupe - panneau {W:.0f} x {H:.0f}")
    c.setStrokeColor(COUPE)
    c.setStrokeOverprint(True)
    c.setLineWidth(0.5)
    for p in PIECES:
        x, y, w, h = p["face"]
        c.rect(M(x), M(y), M(w), M(h), stroke=1, fill=0)
    c.showPage()
    c.save()

    # DXF : contours des faces (calque DECOUPE, rouge) + contour du panneau à imprimer (PANNEAU, à ne pas usiner)
    t = ["0", "SECTION", "2", "HEADER", "9", "$INSUNITS", "70", "4", "0", "ENDSEC", "0", "SECTION", "2", "TABLES",
         "0", "TABLE", "2", "LAYER", "70", "2", "0", "LAYER", "2", "DECOUPE", "70", "0", "62", "1", "6", "CONTINUOUS",
         "0", "LAYER", "2", "PANNEAU", "70", "0", "62", "8", "6", "CONTINUOUS", "0", "ENDTAB", "0", "ENDSEC",
         "0", "SECTION", "2", "ENTITIES"]

    def poly(calque, coul, x, y, w, h):
        o = ["0", "POLYLINE", "8", calque, "62", coul, "66", "1", "70", "1", "10", "0", "20", "0", "30", "0"]
        for px, py in [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]:
            o += ["0", "VERTEX", "8", calque, "10", f"{px:.3f}", "20", f"{py:.3f}", "30", "0"]
        return o + ["0", "SEQEND", "8", calque]

    for p in PIECES:
        t += poly("DECOUPE", "1", *p["face"])
    t += poly("PANNEAU", "8", 0, 0, W, H)
    t += ["0", "ENDSEC", "0", "EOF"]
    (SORTIE / "trait_coupe.dxf").write_text("\n".join(t) + "\n")

    desc = {"schema": "photo-to-cad/reference-box@1", "id": "boite-melamine-60cm", "units": "mm",
            "dictionary": "DICT_5X5_100", "material": "mélaminé blanc 19 mm, Cabineo X",
            "frame": "origine au centre du dessus du dessous ; X vers la droite, Y vers le fond, Z vers le haut ; "
                     "= repère du STEP « 3 faces 600x600 » décalé de (-319, -300, -19)",
            "face_colors": COUL, "visible_face_mm": L, "grid_mm": 10, "object_zone_mm": F["zone"],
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
                                    "visible_drawing_origin_on_panel_mm": list(p["dessin"]),
                                    "faces": pages[p["nom"]]["faces"], "markers": marqueurs}
    (SORTIE / "boite_melamine_60cm.json").write_text(json.dumps(desc, indent=2, ensure_ascii=False))
    print(f"panneau à imprimer {W:.0f} x {H:.0f}", [(p["nom"], p["face"]) for p in PIECES])


if __name__ == "__main__":
    main()
