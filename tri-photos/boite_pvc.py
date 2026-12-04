"""Boîte PVC 1 m : le panneau de dessous (panneau_orientation_1m.pdf) + un mur arrière + un mur de côté.

Les trois panneaux de 1 m × 1 m forment l'intérieur d'un cube ouvert vers le photographe, qui sert aussi de fond
photo. Chaque mur a la couleur de la face de l'objet qui le regarde quand l'objet est debout (mêmes couleurs que
le cube de la page « Cube photo ») :
  - mur arrière : ARRIÈRE (violet), une seule face imprimée ;
  - mur de côté, recto verso : GAUCHE (vert) d'un côté, DROITE (bleu) de l'autre ; on le place à gauche ou à
    droite du dessous, face imprimée correspondante vers l'intérieur.

Produit mur_arriere_1m.pdf, mur_cote_1m.pdf (recto gauche, verso droite) et boite_pvc_1m.json : la position de
tous les marqueurs des trois panneaux dans un seul repère.

Repère de la boîte (le même que celui du panneau de dessous) : origine au centre du dessous, sur sa surface
imprimée ; X vers la droite, Y vers le fond, Z vers le haut ; mm.
Assemblage supposé : les murs sont posés au sol, contre les bords du dessous (à l'extérieur), face imprimée vers
l'intérieur. Leur face intérieure est donc à Y = +500 (arrière) et X = -500 ou +500 (côté), et leur bord bas
est à Z = -e, e étant l'épaisseur du PVC du dessous (3 mm par défaut, à mesurer).
"""
import json
from pathlib import Path

from reportlab.lib.colors import HexColor, white
from reportlab.pdfgen import canvas

from feuilles_orientation import COUL, GRIS, INK, NOM, M, marker_png, regle, texte

ICI = Path(__file__).parent
L = 1000.0                       # côté d'un panneau
MK = 80.0                        # côté des marqueurs
EPAISSEUR = 3.0                  # épaisseur du PVC du dessous (mm), à mesurer
TEINTE = 0.24
# marqueurs : 4 par face imprimée, identifiants libres du dictionnaire 5x5 (0-71 mires, 80-97 feuilles et dessous)
IDS = {"arriere": [72, 73, 74, 75], "gauche": [76, 77, 78, 79], "droite": [88, 89, 98, 99]}
COINS = [(20, 900), (900, 900), (20, 20), (900, 20)]          # coin bas-gauche de chaque marqueur (haut-g, haut-d, bas-g, bas-d)


def monde(face, u, v, e=EPAISSEUR):
    """Point (u, v) du panneau imprimé (u vers la droite, v vers le haut, vu de l'intérieur) -> repère de la boîte."""
    if face == "arriere":
        return [u - L / 2, L / 2, v - e]
    if face == "gauche":                              # vu de l'intérieur, la droite du mur gauche est le fond
        return [-L / 2, u - L / 2, v - e]
    if face == "droite":                              # vu de l'intérieur, la droite du mur droit est l'avant
        return [L / 2, L / 2 - u, v - e]
    raise ValueError(face)


def mur(c, face, bord_libre):
    """Une face imprimée de mur ; bord_libre = côté (« g » ou « d ») qui n'est pas contre un autre mur."""
    c.setFillColor(white)
    c.rect(0, 0, M(L), M(L), stroke=0, fill=1)
    c.setFillColor(HexColor(COUL[face]))
    c.setFillAlpha(TEINTE)
    c.rect(0, 0, M(L), M(L), stroke=0, fill=1)
    c.setFillAlpha(1)
    # quadrillage léger : 10 mm très pâle, 50 mm un peu plus marqué (le mur sert aussi de fond photo)
    c.setStrokeColor(INK)
    for k in range(0, int(L) + 1, 10):
        fort = k % 50 == 0
        c.setStrokeAlpha(0.22 if fort else 0.07)
        c.setLineWidth(0.8 if fort else 0.3)
        c.line(M(k), 0, M(k), M(L))
        c.line(0, M(k), M(L), M(k))
    c.setStrokeAlpha(1)
    # nom de la face, en haut, au-dessus de l'objet
    texte(c, L / 2, 860, NOM[face], 150, HexColor(COUL[face]))
    # réglets : le long du bas (contre le dessous) et du bord libre
    regle(c, 200, 22, 600, False, 1, 14, 14)
    if bord_libre == "g":
        regle(c, 22, 200, 600, True, 1, 14, 14)
    else:
        regle(c, L - 22, 200, 600, True, -1, 14, 14)
    # marqueurs
    marqueurs = []
    for i, (x, y) in zip(IDS[face], COINS):
        c.drawImage(marker_png(i), M(x), M(y), M(MK), M(MK))
        texte(c, x + MK / 2, y + MK + 4 if y < L / 2 else y - 10, str(i), 14, GRIS, "Helvetica")
        coins = [(x, y + MK), (x + MK, y + MK), (x + MK, y), (x, y)]          # ordre ArUco : haut-g, haut-d, bas-d, bas-g
        marqueurs.append({"id": i, "size_mm": MK,
                          "corners_on_panel_mm": [list(p) for p in coins],
                          "corners_mm": [[round(a, 2) for a in monde(face, *p)] for p in coins],
                          "center_mm": [round(a, 2) for a in monde(face, x + MK / 2, y + MK / 2)]})
    # barre de contrôle d'impression (200 mm), en haut
    c.setFillColor(INK)
    c.setStrokeColor(INK)
    c.setLineWidth(0.5)
    c.rect(M(150), M(930), M(100), M(8), stroke=0, fill=1)
    c.rect(M(250), M(930), M(100), M(8), stroke=1, fill=0)
    texte(c, 150, 944, "200 mm", 18, INK, "Helvetica", ancre="g")
    texte(c, L - 14, 5, f"photo-to-cad · boîte PVC 1 m · mur {NOM[face].lower()} · ArUco 5x5 n° {', '.join(map(str, IDS[face]))}",
          14, GRIS, "Helvetica", ancre="d")
    c.showPage()
    return {"face": face, "plane": {"arriere": "Y = +500", "gauche": "X = -500", "droite": "X = +500"}[face],
            "panel_to_box": {"arriere": "X = u - 500, Y = 500, Z = v - e",
                             "gauche": "X = -500, Y = u - 500, Z = v - e",
                             "droite": "X = 500, Y = 500 - u, Z = v - e"}[face],
            "markers": marqueurs}


def main():
    c = canvas.Canvas(str(ICI / "mur_arriere_1m.pdf"), pagesize=(M(L), M(L)))
    c.setTitle("Boîte PVC 1 m - mur arrière")
    arriere = mur(c, "arriere", "d")             # le bord gauche du mur arrière touche le mur de côté s'il est à gauche
    c.save()
    c = canvas.Canvas(str(ICI / "mur_cote_1m.pdf"), pagesize=(M(L), M(L)))
    c.setTitle("Boîte PVC 1 m - mur de côté (recto gauche, verso droite)")
    gauche = mur(c, "gauche", "g")               # bord libre = l'avant, à gauche vu de l'intérieur
    droite = mur(c, "droite", "d")               # bord libre = l'avant, à droite vu de l'intérieur
    c.save()

    dessous = json.loads((ICI / "panneau_orientation_1m.json").read_text())
    desc = {
        "schema": "photo-to-cad/reference-box@1", "id": "boite-pvc-1m", "units": "mm", "dictionary": "DICT_5X5_100",
        "frame": "origine au centre du dessous, sur sa surface imprimée ; X vers la droite, Y vers le fond, Z vers le haut",
        "pvc_thickness_mm": EPAISSEUR,
        "assembly": "murs posés au sol contre les bords du dessous, à l'extérieur, face imprimée vers l'intérieur ; "
                    "Z des murs = hauteur sur le panneau - épaisseur du PVC du dessous",
        "face_colors": COUL,
        "panels": {
            "dessous": {"file": "panneau_orientation_1m.pdf",
                        "sides": {s["side"]: {"pose": s["pose"], "markers": s["markers"]} for s in dessous["sides"]},
                        "note": "repère du panneau = repère de la boîte (z = 0)"},
            "arriere": {"file": "mur_arriere_1m.pdf", **arriere},
            "cote": {"file": "mur_cote_1m.pdf", "double_sided": True,
                     "sides": {"recto": {**gauche, "placed": "à gauche du dessous"},
                               "verso": {**droite, "placed": "à droite du dessous"}},
                     "note": "un seul mur de côté : le projet indique s'il est à gauche ou à droite"},
        },
    }
    (ICI / "boite_pvc_1m.json").write_text(json.dumps(desc, indent=2, ensure_ascii=False))
    print("mur_arriere_1m.pdf, mur_cote_1m.pdf, boite_pvc_1m.json")


if __name__ == "__main__":
    main()
