"""Feuille A3 et panneau 1 m × 1 m, recto verso, aux couleurs des faces du cube de la page « Cube photo ».

Recto : l'objet est DEBOUT. Le centre (sous l'objet) a la couleur du DESSOUS, les bandes celles de l'avant,
        de l'arrière, de la gauche et de la droite.
Verso : l'objet est COUCHÉ SUR SON AVANT (basculé de 90° vers le photographe). Le centre a la couleur de
        l'AVANT, la bande côté photographe celle du DESSUS, la bande du fond celle du DESSOUS ; gauche et droite
        ne changent pas.

Produit feuille_orientation_A3.pdf, panneau_orientation_1m.pdf (2 pages : recto, verso) et leurs .json.
Repère d'une face imprimée : origine au centre de la zone objet, X vers la droite, Y vers le fond (à l'opposé
du photographe), Z vers le haut, en mm. Marqueurs ArUco DICT_5X5_100 (les mires existantes utilisent 0 à 71).
"""
import io
import json
from pathlib import Path

import cv2
from reportlab.lib.colors import CMYKColor, Color, HexColor, white
from reportlab.lib.units import mm
from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

ICI = Path(__file__).parent
# mêmes couleurs que les faces du cube dans index.html
# couleurs franches (Romain, 2026-12-04) : définies en CMJN pour l'impression, équivalents RVB pour l'écran
COUL_CMJN = {"avant": (0, 0.95, 0.90, 0), "arriere": (0.65, 0.90, 0, 0), "gauche": (0.85, 0, 0.95, 0),
             "droite": (1.0, 0.45, 0, 0), "dessus": (0, 0.38, 1.0, 0), "dessous": (0, 1.0, 0, 0)}
COUL = {"avant": "#e30613", "arriere": "#6f2c91", "gauche": "#009640", "droite": "#0074bc",
        "dessus": "#f39c00", "dessous": "#e6007e"}
NOM = {"avant": "AVANT", "arriere": "ARRIÈRE", "gauche": "GAUCHE", "droite": "DROITE", "dessus": "DESSUS",
       "dessous": "DESSOUS"}
INK = HexColor("#1c1d21")
GRIS = HexColor("#9aa0a6")
TEINTE_BANDE = 1.0               # bandes en couleur pleine
TEINTE_CENTRE = 0.0              # carré central blanc : fond neutre pour la photo (Romain, 2026-12-04)

# pose de l'objet sur chaque face imprimée : quelle face de l'objet est au centre, devant, au fond, à gauche, à droite
FACES_IMPRIMEES = {
    "recto": {"pose": "debout", "centre": "dessous", "devant": "avant", "fond": "arriere", "gauche": "gauche",
              "droite": "droite",
              "object_to_sheet": "identité : X objet = X feuille, Y objet = Y feuille, Z objet = Z feuille"},
    "verso": {"pose": "couche-sur-avant", "centre": "avant", "devant": "dessus", "fond": "dessous",
              "gauche": "gauche", "droite": "droite",
              "object_to_sheet": "rotation de -90° autour de X : Z objet (dessus) -> -Y feuille (vers le photographe), "
                                 "Y objet (arrière) -> +Z feuille (vers le haut), -Y objet (avant) -> -Z feuille (contre la feuille)"},
}

FORMATS = {
    "A3": {"fichier": "feuille_orientation_A3", "W": 420.0, "H": 297.0, "cx": 210.0, "cy": 150.0, "zone": 160.0,
           "bande": 24.0, "mark": 30.0, "nom_pt": 26, "coin_pt": 8, "centre_pt": 12, "grille_forte": None,
           "ids": {"recto": [90, 91, 92, 93], "verso": [80, 81, 82, 83]},
           "marques": [(22, 252), (368, 252), (22, 36), (368, 36)],
           "regles": [(70, 10, 280, False, 1), (10, 75, 150, True, 1)], "regle_fs": 6, "regle_t": 8,
           "barre": {"x": 400, "y": 100, "long": 100, "ep": 4, "vertical": True, "fs": 7},
           "pied_fs": 6, "titre": "feuille d'orientation A3"},
    # 1 m : bandes jusqu'au bord, réglets et repères dans les bandes -> carré central de 700 mm
    "1m": {"fichier": "panneau_orientation_1m", "W": 1000.0, "H": 1000.0, "cx": 500.0, "cy": 500.0, "zone": 800.0,
           "bande": 100.0, "plein": True, "nom_centre": 26.0, "mark": 64.0, "marge_mk": 6.0, "nom_pt": 72, "coin_pt": 28,
           "centre_pt": 40, "grille_forte": 50,
           "ids": {"recto": [94, 95, 96, 97], "verso": [84, 85, 86, 87]},
           "marques": [(14, 922), (922, 922), (14, 14), (922, 14)],
           "regles": [(100, 8, 800, False, 1), (100, 992, 800, False, -1), (8, 100, 800, True, 1),
                      (992, 100, 800, True, -1)], "regle_fs": 32, "regle_t": 10, "regle_pas": 50,
           "pied_fs": 14, "titre": "panneau d'orientation 1 m"},
    # boîte en mélaminé 600 × 600 (Romain, 2026-12-04) : même mise en page à l'échelle 0,6
    "60cm": {"fichier": "panneau_orientation_60cm", "W": 600.0, "H": 600.0, "cx": 300.0, "cy": 300.0, "zone": 460.0,
             "bande": 70.0, "plein": True, "nom_centre": 20.0, "mark": 50.0, "marge_mk": 5.0, "nom_pt": 52, "coin_pt": 20,
             "centre_pt": 30, "grille_forte": 50,
             "ids": {"recto": [94, 95, 96, 97], "verso": [84, 85, 86, 87]},
             "marques": [(10, 540), (540, 540), (10, 10), (540, 10)],
             "regles": [(70, 6, 460, False, 1), (70, 594, 460, False, -1), (6, 70, 460, True, 1),
                        (594, 70, 460, True, -1)], "regle_fs": 24, "regle_t": 8, "regle_pas": 50,
             "pied_fs": 10, "titre": "panneau d'orientation 60 cm"},
}


def nom_coul(cle):
    """Couleur du nom et des graduations sur leur bande : blanc sur couleur pleine."""
    if TEINTE_BANDE < 0.8:
        return fonce(cle)
    return white                     # tout le texte en blanc (Romain, 2026-12-04) ; jaune foncé pour le contraste


def fonce(cle, f=0.62):
    """Teinte foncée d'une couleur de face : texte bien contrasté sur sa bande."""
    h = COUL[cle].lstrip("#")
    return HexColor("#" + "".join(f"{int(int(h[i:i + 2], 16) * f):02x}" for i in (0, 2, 4)))


def M(v):
    return v * mm


def marker_png(i, px=600):
    d = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_5X5_100)
    g = Image.fromarray(cv2.aruco.generateImageMarker(d, i, px))
    # en CMJN, noir = K seul (pour l'impression : aucun objet RVB ni niveaux de gris dans les PDF)
    cmyk = Image.merge("CMYK", [Image.new("L", g.size, 0)] * 3 + [g.point(lambda v: 255 - v)])
    return ImageReader(cmyk)


def texte(c, x, y, s, size, color=INK, font="Helvetica-Bold", ancre="c", rot=0):
    c.saveState()
    c.translate(M(x), M(y))
    c.rotate(rot)
    c.setFillColor(color)
    c.setFont(font, size)
    {"c": c.drawCentredString, "g": c.drawString, "d": c.drawRightString}[ancre](0, 0, s)
    c.restoreState()


def regle(c, x0, y0, longueur, vertical, sens, fs, t10, pas=10, coul=INK):
    """Réglet ; sens = 1 traits vers le haut/la droite, -1 vers le bas/la gauche.

    pas = 10 : graduations au mm, chiffres tous les 10 mm (A3).
    pas = 50 : gros réglet pour impression grand format : traits tous les 10 mm, trait long et chiffre tous les
    50 mm (chaque chiffre est au bout de son trait long).
    Les chiffres se lisent depuis le bord où est le réglet (pied des chiffres vers ce bord)."""
    c.setStrokeColor(coul)
    gros = pas > 10
    for k in range(0, int(longueur) + 1, 10 if gros else 1):
        if gros:
            num = k % pas == 0
            t = sens * (t10 * 2 if num else t10)
            c.setLineWidth(3.5 if num else 2)
        else:
            num = k % 10 == 0
            t = sens * (t10 if k % 10 == 0 else t10 * 5 / 8 if k % 5 == 0 else t10 * 2.5 / 8)
            c.setLineWidth(0.35 if k % 10 == 0 else 0.2)
        if vertical:
            c.line(M(x0), M(y0 + k), M(x0 + t), M(y0 + k))
            if num:
                texte(c, x0 + t + sens * 2, y0 + k, str(k), fs, coul, font="Helvetica-Bold" if gros else "Helvetica",
                      rot=-90 if sens > 0 else 90)
        else:
            c.line(M(x0 + k), M(y0), M(x0 + k), M(y0 + t))
            if num:
                texte(c, x0 + k, y0 + t + sens * 2, str(k), fs, coul, font="Helvetica-Bold" if gros else "Helvetica",
                      rot=0 if sens > 0 else 180)
    c.setLineWidth(3 if gros else 0.5)
    if vertical:
        c.line(M(x0), M(y0), M(x0), M(y0 + longueur))
    else:
        c.line(M(x0), M(y0), M(x0 + longueur), M(y0))


def teinte(couleur, alpha):
    """Couleur posée à alpha sur du blanc, en couleur opaque (#rrggbb)."""
    h = couleur.lstrip("#")
    return "#" + "".join(f"{round(255 - alpha * (255 - int(h[i:i + 2], 16))):02x}" for i in (0, 2, 4))


def cmjn(col):
    """RVB -> CMJN simple (sans profil ICC) ; les gris et le noir passent en noir seul (K)."""
    if not hasattr(col, "rgb") or isinstance(col, CMYKColor):
        return col
    r, g, b = col.rgb()
    k = 1 - max(r, g, b)
    if max(r, g, b) - min(r, g, b) < 0.03:      # neutre : noir seul, pas de noir composite
        return CMYKColor(0, 0, 0, round(k, 4))
    return CMYKColor(*[round((1 - v - k) / (1 - k), 4) for v in (r, g, b)], round(k, 4))


class CanvasCMJN(canvas.Canvas):
    """Canvas dont toutes les couleurs de remplissage et de trait sont écrites en CMJN (DeviceCMYK)."""

    def setFillColor(self, col, alpha=None):
        super().setFillColor(cmjn(col), alpha)

    def setStrokeColor(self, col, alpha=None):
        super().setStrokeColor(cmjn(col), alpha)


def polygone(c, pts, couleur, alpha):
    p = c.beginPath()
    p.moveTo(M(pts[0][0]), M(pts[0][1]))
    for x, y in pts[1:]:
        p.lineTo(M(x), M(y))
    p.close()
    # teinte opaque (couleur mélangée au blanc) plutôt qu'une transparence : même rendu sur fond blanc, et pas
    # d'aplatissement de transparence chez l'imprimeur (source de filets blancs)
    cle = next((k for k, v in COUL.items() if v == couleur), None)
    if isinstance(c, CanvasCMJN) and cle:          # teinte exacte en CMJN : chaque encre x alpha
        c.setFillColor(CMYKColor(*[v * alpha for v in COUL_CMJN[cle]]))
    else:
        c.setFillColor(HexColor(teinte(couleur, alpha)))
    c.drawPath(p, stroke=0, fill=1)


def page(c, F, cote, pose=None, ids=None, pied=None, fin=True):
    """Une face imprimée : carré central + 4 bandes. pose = faces au centre, devant (bas de page), fond (haut), gauche, droite."""
    pose = pose or FACES_IMPRIMEES[cote]
    ids = ids or F["ids"][cote]
    cx, cy, h, b = F["cx"], F["cy"], F["zone"] / 2, F["bande"]
    # zone objet : fond blanc puis teinte de la face posée contre la feuille
    c.setFillColor(white)
    c.rect(M(cx - h), M(cy - h), M(2 * h), M(2 * h), stroke=0, fill=1)
    polygone(c, [(cx - h, cy - h), (cx + h, cy - h), (cx + h, cy + h), (cx - h, cy + h)],
             COUL[pose["centre"]], TEINTE_CENTRE)
    # bandes, coins à onglet
    for place, pts in {
        "devant": [(-h, -h), (h, -h), (h + b, -h - b), (-h - b, -h - b)],
        "fond": [(-h, h), (h, h), (h + b, h + b), (-h - b, h + b)],
        "gauche": [(-h, -h), (-h, h), (-h - b, h + b), (-h - b, -h - b)],
        "droite": [(h, -h), (h, h), (h + b, h + b), (h + b, -h - b)],
    }.items():
        polygone(c, [(cx + x, cy + y) for x, y in pts], COUL[pose[place]], TEINTE_BANDE)
    # quadrillage 10 mm (et traits forts tous les 50 mm sur le panneau)
    fond = HexColor(teinte(COUL[pose["centre"]], TEINTE_CENTRE))
    fond_k = [v * TEINTE_CENTRE for v in COUL_CMJN[pose["centre"]]]
    for k in range(0, int(2 * h) + 1, 10):
        fort = F["grille_forte"] and k % F["grille_forte"] == 0
        a = 0.35 if fort else 0.15                # trait opaque, mélange de l'encre et du fond (pas de transparence)
        if isinstance(c, CanvasCMJN):
            c.setStrokeColor(CMYKColor(*[v * (1 - a) for v in fond_k[:3]], fond_k[3] * (1 - a) + a))
        else:
            c.setStrokeColor(Color(*[fond.rgb()[j] * (1 - a) + INK.rgb()[j] * a for j in range(3)]))
        c.setLineWidth(0.8 if fort else 0.3)
        c.line(M(cx - h + k), M(cy - h), M(cx - h + k), M(cy + h))
        c.line(M(cx - h), M(cy - h + k), M(cx + h), M(cy - h + k))
    c.setStrokeAlpha(1)
    c.setStrokeColor(INK)
    c.setLineWidth(0.5 if F["zone"] < 300 else 1.2)
    c.setDash(3, 2)
    c.line(M(cx), M(cy - h), M(cx), M(cy + h))
    c.line(M(cx - h), M(cy), M(cx + h), M(cy))
    c.setDash()
    c.setLineWidth(1 if F["zone"] < 300 else 2.5)
    c.rect(M(cx - h), M(cy - h), M(2 * h), M(2 * h), stroke=1, fill=0)
    # noms des bandes (le centre se reconnaît à sa couleur ; l'objet le cache de toute façon)
    n = F["nom_pt"]
    centre_nom = F.get("nom_centre", b / 2)   # distance du bord du carré au milieu du nom (le réglet occupe le bord sur 1 m)
    m = centre_nom + n * 0.3528 * 0.36          # + demi-hauteur des capitales : texte centré
    texte(c, cx, cy - h - m, NOM[pose["devant"]], n, nom_coul(pose["devant"]))
    # chaque nom se lit depuis son côté : pied des lettres vers le bord de la feuille
    texte(c, cx, cy + h + m, NOM[pose["fond"]], n, nom_coul(pose["fond"]), rot=180)
    texte(c, cx - h - m, cy, NOM[pose["gauche"]], n, nom_coul(pose["gauche"]), rot=-90)
    texte(c, cx + h + m, cy, NOM[pose["droite"]], n, nom_coul(pose["droite"]), rot=90)
    # diagonales : vues entre deux bandes (pas sur le grand format, où les coins portent les repères)
    for sx, sy, a, z in ([] if F.get("plein") else  [(-1, -1, "devant", "gauche"), (1, -1, "devant", "droite"),
                         (-1, 1, "fond", "gauche"), (1, 1, "fond", "droite")]):
        c.setLineWidth(0.6 if F["zone"] < 300 else 2)
        c.line(M(cx + sx * h), M(cy + sy * h), M(cx + sx * (h + b + 4 * F["coin_pt"] / 8)),
               M(cy + sy * (h + b + 4 * F["coin_pt"] / 8)))
        lab = f"{NOM[pose[a]].lower()}-{NOM[pose[z]].lower()}"
        r = h + b + 5 * F["coin_pt"] / 8
        rot = {(-1, -1): -45, (1, -1): 45, (-1, 1): -135, (1, 1): 135}[(sx, sy)]   # lisible depuis ce coin
        texte(c, cx + sx * r, cy + sy * r, lab, F["coin_pt"], INK, "Helvetica-Bold", rot=rot)
    # réglets
    for x0, y0, lg, vert, sens in F["regles"]:
        # même couleur que le nom de la bande : blanc sur couleur pleine, encre sur le jaune
        place = ("gauche" if x0 < cx else "droite") if vert else ("devant" if y0 < cy else "fond")
        regle(c, x0, y0, lg, vert, sens, F["regle_fs"], F["regle_t"], F.get("regle_pas", 10),
              nom_coul(pose[place]) if F.get("plein") else INK)
    # marqueurs
    marqueurs = []
    mk = F["mark"]
    for i, (x, y) in zip(ids, F["marques"]):
        if F.get("plein"):                    # marge blanche autour du repère, posé dans le coin coloré
            c.setFillColor(white)
            e = F.get("marge_mk", 12)
            c.rect(M(x - e), M(y - e), M(mk + 2 * e), M(mk + 2 * e), stroke=0, fill=1)
        c.drawImage(marker_png(i), M(x), M(y), M(mk), M(mk))
        marqueurs.append({"id": i, "size_mm": mk, "center_mm": [round(x + mk / 2 - cx, 2), round(y + mk / 2 - cy, 2), 0.0],
                          "corners_mm": [[round(x - cx, 2), round(y + mk - cy, 2), 0.0],
                                         [round(x + mk - cx, 2), round(y + mk - cy, 2), 0.0],
                                         [round(x + mk - cx, 2), round(y - cy, 2), 0.0],
                                         [round(x - cx, 2), round(y - cy, 2), 0.0]]})
    # barres de contrôle d'impression : une horizontale, une verticale sur le grand format (l'échelle d'une
    # imprimante peut différer entre les deux sens)
    barres = []
    for B in ([F["barre"]] if "barre" in F else []) + ([F["barre2"]] if "barre2" in F else []):
        c.setFillColor(INK)
        c.setStrokeColor(INK)
        c.setLineWidth(0.5)
        demi = B["long"] / 2
        if B["vertical"]:
            c.rect(M(B["x"]), M(B["y"]), M(B["ep"]), M(demi), stroke=0, fill=1)
            c.rect(M(B["x"]), M(B["y"] + demi), M(B["ep"]), M(demi), stroke=1, fill=0)
            gauche = B["x"] < cx
            texte(c, B["x"] + (B["ep"] + 4 if gauche else -4), B["y"] + demi, f"{B['long']:.0f} mm", B["fs"], INK,
                  "Helvetica", rot=-90 if gauche else 90)
            barres.append({"from_mm": [B["x"] + B["ep"] / 2 - cx, B["y"] - cy], "to_mm": [B["x"] + B["ep"] / 2 - cx, B["y"] + B["long"] - cy], "length_mm": B["long"]})
        else:
            c.rect(M(B["x"]), M(B["y"]), M(demi), M(B["ep"]), stroke=0, fill=1)
            c.rect(M(B["x"] + demi), M(B["y"]), M(demi), M(B["ep"]), stroke=1, fill=0)
            texte(c, B["x"] + demi, B["y"] + B["ep"] + 4, f"{B['long']:.0f} mm", B["fs"], INK, "Helvetica")
            barres.append({"from_mm": [B["x"] - cx, B["y"] + B["ep"] / 2 - cy], "to_mm": [B["x"] + B["long"] - cx, B["y"] + B["ep"] / 2 - cy], "length_mm": B["long"]})
    # pas de texte de pied ni de numéro sous les marqueurs (demande de Romain) : le programme lit le code lui-même
    if fin:
        c.showPage()
    return {"side": cote, "pose": pose.get("pose"), "object_to_sheet": pose.get("object_to_sheet"),
            "faces": {"centre": pose["centre"], "devant (côté photographe, -Y)": pose["devant"],
                      "fond (+Y)": pose["fond"], "gauche (-X)": pose["gauche"], "droite (+X)": pose["droite"]},
            "markers": marqueurs, "print_check_bars": barres}


def fabriquer(cle):
    F = FORMATS[cle]
    out = ICI / (F["fichier"] + ".pdf")
    c = canvas.Canvas(str(out), pagesize=(M(F["W"]), M(F["H"])))
    c.setTitle(f"{F['titre'].capitalize()} - recto verso aux couleurs du cube")
    cotes = [page(c, F, cote) for cote in ("recto", "verso")]
    c.save()
    h = F["zone"] / 2
    desc = {"schema": "photo-to-cad/reference-sheet@2", "id": "orientation-" + cle.lower(),
            "page_mm": [F["W"], F["H"]], "units": "mm", "double_sided": True,
            "frame": "origine au centre de la zone objet ; X vers la droite, Y vers le fond (à l'opposé du photographe), Z vers le haut",
            "face_colors": COUL, "object_zone_mm": [-h, -h, h, h], "grid_mm": 10, "dictionary": "DICT_5X5_100",
            "rulers": [{"from_mm": [x0 - F["cx"], y0 - F["cy"]],
                        "to_mm": [x0 - F["cx"] + (0 if v else lg), y0 - F["cy"] + (lg if v else 0)], "graduation_mm": 1}
                       for x0, y0, lg, v, _ in F["regles"]],
            "sides": cotes}
    (ICI / (F["fichier"] + ".json")).write_text(json.dumps(desc, indent=2, ensure_ascii=False))
    print(out)


if __name__ == "__main__":
    for cle in FORMATS:
        fabriquer(cle)
