"""Boîte PVC 1 m : le panneau de dessous (panneau_orientation_1m.pdf) + un mur arrière + un mur de côté.

Les trois panneaux de 1 m × 1 m forment l'intérieur d'un cube ouvert vers le photographe, qui sert aussi de fond
photo. Chaque mur a la même mise en page que le dessous : un carré central à la couleur de sa face et 4 bandes aux
couleurs des faces voisines, vues de l'intérieur (mêmes couleurs que le cube de la page « Cube photo ») :
  - mur arrière : centre ARRIÈRE, bas DESSOUS, haut DESSUS, gauche GAUCHE, droite DROITE ;
  - mur de côté, recto verso : centre GAUCHE (bandes AVANT à gauche, ARRIÈRE à droite) d'un côté, centre DROITE
    (ARRIÈRE à gauche, AVANT à droite) de l'autre ; on le place à gauche ou à droite du dessous.

Produit mur_arriere_1m.pdf, mur_cote_1m.pdf (recto gauche, verso droite) et boite_pvc_1m.json : la position de
tous les marqueurs des trois panneaux dans un seul repère.

Repère de la boîte (le même que celui du panneau de dessous) : origine au centre du dessous, sur sa surface
imprimée ; X vers la droite, Y vers le fond, Z vers le haut ; mm.
Assemblage (mélaminé 19 mm, Cabineo X, voir plaques_pvc.py) : les murs sont posés au sol contre les chants du
dessous, face imprimée vers l'intérieur. Leur face intérieure est à Y = +500 (arrière) et X = -500 ou +500 (côté) ;
leur dessin de 1000 × 1000 commence au niveau du dessus du dessous (Z = 0), les EPAISSEUR mm du bas étant cachés.
"""
import json
from pathlib import Path

from reportlab.pdfgen import canvas

from feuilles_orientation import COUL, FORMATS, NOM, M, page

ICI = Path(__file__).parent
L = 1000.0                       # côté d'un panneau
MK = 80.0                        # côté des marqueurs
EPAISSEUR = 19.0                 # mélaminé blanc 19 mm (Romain, 2026-12-04)
# marqueurs : 4 par face imprimée, identifiants libres du dictionnaire 5x5 (0-71 mires, 80-97 feuilles et dessous)
IDS = {"arriere": [72, 73, 74, 75], "gauche": [76, 77, 78, 79], "droite": [88, 89, 98, 99]}


def monde(face, u, v):
    """Point (u, v) du dessin d'un mur (u vers la droite, v vers le haut, vu de l'intérieur) -> repère de la boîte.
    Le dessin commence au niveau du dessus du dessous (v = 0 -> Z = 0) : les murs, posés au sol, ont EPAISSEUR mm de
    plus en bas, cachés par le chant du dessous (voir plaques_pvc.py)."""
    if face == "arriere":
        return [u - L / 2, L / 2, v]
    if face == "gauche":                              # vu de l'intérieur, la droite du mur gauche est le fond
        return [-L / 2, u - L / 2, v]
    if face == "droite":                              # vu de l'intérieur, la droite du mur droit est l'avant
        return [L / 2, L / 2 - u, v]
    raise ValueError(face)


# même mise en page que le panneau de dessous : carré central = la face du mur, bandes = faces voisines,
# vues depuis l'intérieur de la boîte (bas de page = contre le dessous)
FACES_MUR = {
    "arriere": {"centre": "arriere", "devant": "dessous", "fond": "dessus", "gauche": "gauche", "droite": "droite"},
    "gauche": {"centre": "gauche", "devant": "dessous", "fond": "dessus", "gauche": "avant", "droite": "arriere"},
    "droite": {"centre": "droite", "devant": "dessous", "fond": "dessus", "gauche": "arriere", "droite": "avant"},
}


def mur(c, face, bord_libre=None):
    F = FORMATS["1m"]
    d = page(c, F, face, pose=FACES_MUR[face], ids=IDS[face],
             pied=f"photo-to-cad · boîte PVC 1 m · mur {NOM[face].lower()} · ArUco 5x5 n° {', '.join(map(str, IDS[face]))}")
    marqueurs = []
    for m in d["markers"]:
        coins = [(x + F["cx"], y + F["cy"]) for x, y, _ in m["corners_mm"]]
        cu = (coins[0][0] + coins[1][0]) / 2, (coins[0][1] + coins[3][1]) / 2
        marqueurs.append({"id": m["id"], "size_mm": m["size_mm"], "corners_on_panel_mm": [list(p) for p in coins],
                          "corners_mm": [[round(a, 2) for a in monde(face, *p)] for p in coins],
                          "center_mm": [round(a, 2) for a in monde(face, *cu)]})
    bandes = FACES_MUR[face]
    return {"face": face, "plane": {"arriere": "Y = +500", "gauche": "X = -500", "droite": "X = +500"}[face],
            "panel_to_box": {"arriere": "X = u - 500, Y = 500, Z = v",
                             "gauche": "X = -500, Y = u - 500, Z = v",
                             "droite": "X = 500, Y = 500 - u, Z = v"}[face],
            "layout": {"centre": bandes["centre"], "bas (contre le dessous)": bandes["devant"], "haut": bandes["fond"],
                       "gauche (vu de l'intérieur)": bandes["gauche"], "droite (vu de l'intérieur)": bandes["droite"]},
            "markers": marqueurs}


def main():
    c = canvas.Canvas(str(ICI / "mur_arriere_1m.pdf"), pagesize=(M(L), M(L)))
    c.setTitle("Boîte PVC 1 m - mur arrière")
    arriere = mur(c, "arriere")
    c.save()
    c = canvas.Canvas(str(ICI / "mur_cote_1m.pdf"), pagesize=(M(L), M(L)))
    c.setTitle("Boîte PVC 1 m - mur de côté (recto gauche, verso droite)")
    gauche = mur(c, "gauche")
    droite = mur(c, "droite")
    c.save()

    dessous = json.loads((ICI / "panneau_orientation_1m.json").read_text())
    desc = {
        "schema": "photo-to-cad/reference-box@1", "id": "boite-pvc-1m", "units": "mm", "dictionary": "DICT_5X5_100",
        "frame": "origine au centre du dessous, sur sa surface imprimée ; X vers la droite, Y vers le fond, Z vers le haut",
        "panel_thickness_mm": EPAISSEUR, "material": "mélaminé blanc 19 mm, assemblage Cabineo X",
        "assembly": "murs posés au sol contre les chants du dessous, face imprimée vers l'intérieur ; le dessin de "
                    "chaque mur commence au niveau du dessus du dessous (Z = hauteur sur le dessin) ; mur arrière "
                    "plus large (1000 + 2 × 19) qui couvre le bout du mur de côté",
        "face_colors": COUL,
        "panels": {
            "dessous": {"file": "panneau_orientation_1m.pdf",
                        "sides": {s["side"]: {"pose": s["pose"], "markers": s["markers"]} for s in dessous["sides"]},
                        "note": "repère du panneau = repère de la boîte (z = 0)"},
            "arriere": {"file": "mur_arriere_1m.pdf", **arriere},
            "cote": {"file": "plaques/ (deux panneaux séparés)", "double_sided": False,
                     "sides": {"recto": {**gauche, "placed": "à gauche du dessous"},
                               "verso": {**droite, "placed": "à droite du dessous"}},
                     "note": "deux murs de côté imprimés chacun d'un seul côté (gauche, droit) ; un seul est monté : "
                             "le projet indique s'il est à gauche ou à droite"},
        },
    }
    (ICI / "boite_pvc_1m.json").write_text(json.dumps(desc, indent=2, ensure_ascii=False))
    print("mur_arriere_1m.pdf, mur_cote_1m.pdf, boite_pvc_1m.json")


if __name__ == "__main__":
    main()
