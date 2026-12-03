"""Feuille d'orientation A3 et panneau 1 m × 1 m pour le tri des photos par vue (sans scanner).

Produit feuille_orientation_A3.pdf / panneau_orientation_1m.pdf et leurs .json (positions des repères).
Repère de la feuille : origine au centre de la zone objet, X vers DROITE, Y vers ARRIÈRE, Z vers le haut, en mm.
Marqueurs ArUco DICT_5X5_100, identifiants 90 à 93 (libres : les mires existantes utilisent 0 à 71).
"""
import io
import json
from pathlib import Path

import cv2
import numpy as np
from reportlab.lib.colors import HexColor, black, white
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

ICI = Path(__file__).parent
W, H = 420.0, 297.0                  # A3 paysage, mm
CX, CY = 210.0, 150.0                # centre de la zone objet (coordonnées papier, origine en bas à gauche)
ZONE = 160.0                          # côté de la zone objet
MARK = 30.0                           # côté des marqueurs
COUL = {"avant": "#d64531", "arriere": "#7a5ba6", "gauche": "#2e9b5f", "droite": "#2f6fd1"}
INK = HexColor("#1c1d21")
GRIS = HexColor("#9aa0a6")
PALE = HexColor("#e6e8eb")


def marker_png(i, px=300):
    d = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_5X5_100)
    img = cv2.aruco.generateImageMarker(d, i, px)
    ok, buf = cv2.imencode(".png", img)
    return ImageReader(io.BytesIO(buf.tobytes()))


def M(v):
    return v * mm


def texte(c, x, y, s, size, color=INK, font="Helvetica-Bold", ancre="c", rot=0):
    c.saveState()
    c.translate(M(x), M(y))
    c.rotate(rot)
    c.setFillColor(color)
    c.setFont(font, size)
    {"c": c.drawCentredString, "g": c.drawString, "d": c.drawRightString}[ancre](0, 0, s)
    c.restoreState()


def regle(c, x0, y0, longueur, vertical=False, fs=6, k10=8):
    """Réglet gradué en mm : petits traits 2 mm, 5 mm tous les 5, 8 mm tous les 10, chiffres tous les 10."""
    c.setStrokeColor(INK)
    for k in range(int(longueur) + 1):
        t = k10 if k % 10 == 0 else k10 * 5 / 8 if k % 5 == 0 else k10 * 2.5 / 8
        c.setLineWidth(0.35 if k % 10 == 0 else 0.2)
        if vertical:
            c.line(M(x0), M(y0 + k), M(x0 + t), M(y0 + k))
            if k % 10 == 0 and k:
                texte(c, x0 + k10 + 1.5, y0 + k - fs / 6, str(k), fs, font="Helvetica", ancre="g")
        else:
            c.line(M(x0 + k), M(y0), M(x0 + k), M(y0 + t))
            if k % 10 == 0 and k:
                texte(c, x0 + k, y0 + k10 + 1.5, str(k), fs, font="Helvetica")
    c.setLineWidth(0.5)
    if vertical:
        c.line(M(x0), M(y0), M(x0), M(y0 + longueur))
    else:
        c.line(M(x0), M(y0), M(x0 + longueur), M(y0))


def main():
    out = ICI / "feuille_orientation_A3.pdf"
    c = canvas.Canvas(str(out), pagesize=landscape(A3))
    c.setTitle("Feuille d'orientation A3 - tri des photos par vue")
    h = ZONE / 2

    # bandes de couleur des quatre côtés, coins à onglet
    B = 24.0
    for nom, pts in {
        "avant": [(-h, -h), (h, -h), (h + B, -h - B), (-h - B, -h - B)],
        "arriere": [(-h, h), (h, h), (h + B, h + B), (-h - B, h + B)],
        "gauche": [(-h, -h), (-h, h), (-h - B, h + B), (-h - B, -h - B)],
        "droite": [(h, -h), (h, h), (h + B, h + B), (h + B, -h - B)],
    }.items():
        p = c.beginPath()
        p.moveTo(M(CX + pts[0][0]), M(CY + pts[0][1]))
        for x, y in pts[1:]:
            p.lineTo(M(CX + x), M(CY + y))
        p.close()
        c.setFillColor(HexColor(COUL[nom]))
        c.setFillAlpha(0.18)
        c.drawPath(p, stroke=0, fill=1)
        c.setFillAlpha(1)

    # zone objet : quadrillage 10 mm, axes
    c.setFillColor(white)
    c.rect(M(CX - h), M(CY - h), M(ZONE), M(ZONE), stroke=0, fill=1)
    c.setStrokeColor(PALE)
    c.setLineWidth(0.3)
    for k in range(0, int(ZONE) + 1, 10):
        c.line(M(CX - h + k), M(CY - h), M(CX - h + k), M(CY + h))
        c.line(M(CX - h), M(CY - h + k), M(CX + h), M(CY - h + k))
    c.setStrokeColor(GRIS)
    c.setLineWidth(0.5)
    c.setDash(3, 2)
    c.line(M(CX), M(CY - h), M(CX), M(CY + h))
    c.line(M(CX - h), M(CY), M(CX + h), M(CY))
    c.setDash()
    c.setStrokeColor(INK)
    c.setLineWidth(1)
    c.rect(M(CX - h), M(CY - h), M(ZONE), M(ZONE), stroke=1, fill=0)
    c.circle(M(CX), M(CY), M(3), stroke=1, fill=0)
    texte(c, CX, CY - h + 5, "Posez l'objet ici, sa face avant tournée vers AVANT", 9, GRIS, "Helvetica")

    # noms des côtés
    texte(c, CX, CY - h - 14, "AVANT", 26, HexColor(COUL["avant"]))
    texte(c, CX, CY - h - 21, "le côté où vous vous tenez", 8, INK, "Helvetica")
    texte(c, CX, CY + h + 9, "ARRIÈRE", 26, HexColor(COUL["arriere"]))
    texte(c, CX - h - 9, CY, "GAUCHE", 26, HexColor(COUL["gauche"]), rot=90)
    texte(c, CX + h + 9, CY, "DROITE", 26, HexColor(COUL["droite"]), rot=-90)

    # coins de la zone : vues 3/4 (arêtes verticales)
    for sx, sy, lab in [(-1, -1, "3/4 avant-gauche"), (1, -1, "3/4 avant-droite"),
                        (-1, 1, "3/4 arrière-gauche"), (1, 1, "3/4 arrière-droite")]:
        c.setStrokeColor(INK)
        c.setLineWidth(0.6)
        c.line(M(CX + sx * h), M(CY + sy * h), M(CX + sx * (h + B + 4)), M(CY + sy * (h + B + 4)))
        texte(c, CX + sx * (h + B + 5), CY + sy * (h + B + 5) + (1 if sy > 0 else -3), lab, 8, INK,
              "Helvetica-Bold", ancre="g" if sx > 0 else "d")

    # réglets : bas et gauche
    regle(c, 70, 10, 280)
    texte(c, 72, 22, "réglet, mm", 7, GRIS, "Helvetica", ancre="g")
    regle(c, 10, 75, 150, vertical=True)

    # marqueurs ArUco aux quatre coins
    places = [(90, 22, 252), (91, 368, 252), (92, 22, 36), (93, 368, 36)]   # coin bas-gauche de chaque marqueur
    marqueurs = []
    for i, x, y in places:
        c.drawImage(marker_png(i), M(x), M(y), M(MARK), M(MARK))
        texte(c, x + MARK / 2, y - 4, f"repère {i}", 6, GRIS, "Helvetica")
        cx, cy = x + MARK / 2, y + MARK / 2
        marqueurs.append({"id": i, "size_mm": MARK, "center_mm": [round(cx - CX, 2), round(cy - CY, 2), 0.0],
                          "corners_mm": [[round(x - CX, 2), round(y + MARK - CY, 2), 0.0],
                                         [round(x + MARK - CX, 2), round(y + MARK - CY, 2), 0.0],
                                         [round(x + MARK - CX, 2), round(y - CY, 2), 0.0],
                                         [round(x - CX, 2), round(y - CY, 2), 0.0]]})

    # contrôle d'impression et pièce de 1 €
    bx, by = 330, 150
    c.setFillColor(INK)
    c.setStrokeColor(INK)
    c.rect(M(400), M(100), M(4), M(50), stroke=0, fill=1)
    c.rect(M(400), M(150), M(4), M(50), stroke=1, fill=0)
    texte(c, 396, 150, "barre de contrôle : 100 mm", 7, INK, "Helvetica", rot=90)
    texte(c, bx, by + 34, "Contrôle d'impression", 9, INK, "Helvetica-Bold", ancre="g")
    texte(c, bx, by + 27, "La barre à droite doit mesurer", 7.5, INK, "Helvetica", ancre="g")
    texte(c, bx, by + 21, "100 mm. Sinon, réimprimez à", 7.5, INK, "Helvetica", ancre="g")
    texte(c, bx, by + 15, "100 % (taille réelle).", 7.5, INK, "Helvetica", ancre="g")
    c.setStrokeColor(INK)
    c.setLineWidth(0.5)
    c.circle(M(bx + 12), M(by - 4), M(23.25 / 2), stroke=1, fill=0)
    texte(c, bx + 28, by - 2, "Pièce de 1 €", 8, INK, "Helvetica-Bold", ancre="g")
    texte(c, bx + 28, by - 8, "diamètre 23,25 mm", 7.5, INK, "Helvetica", ancre="g")

    # mode d'emploi, à gauche
    lignes = ["Mode d'emploi", "1. Imprimez en A3, taille réelle.", "2. Posez l'objet au centre,",
              "    face avant vers AVANT.", "3. Laissez le réglet et les 4",
              "    repères carrés visibles.", "4. Ajoutez une pièce ou un réglet",
              "    à côté de l'objet si possible.", "5. Dans l'appli, touchez la vue",
              "    sur le cube, puis photographiez."]
    for k, s in enumerate(lignes):
        texte(c, 30, 200 - k * 6.2, s, 8 if k else 9, INK, "Helvetica-Bold" if k == 0 else "Helvetica", ancre="g")

    texte(c, W - 12, 4.5, "photo-to-cad · feuille d'orientation A3 · repère : origine au centre, X vers droite, "
          "Y vers arrière · marqueurs ArUco 5x5 n° 90 à 93", 6, GRIS, "Helvetica", ancre="d")
    c.showPage()
    c.save()

    desc = {"schema": "photo-to-cad/reference-sheet@1", "id": "orientation-a3", "page": "A3", "orientation": "landscape",
            "units": "mm", "frame": "origine au centre de la zone objet ; X vers DROITE, Y vers ARRIÈRE, Z vers le haut",
            "object_zone_mm": [-ZONE / 2, -ZONE / 2, ZONE / 2, ZONE / 2], "grid_mm": 10,
            "dictionary": "DICT_5X5_100", "markers": marqueurs,
            "rulers": [{"from_mm": [70 - CX, 10 - CY], "to_mm": [350 - CX, 10 - CY], "graduation_mm": 1},
                       {"from_mm": [10 - CX, 75 - CY], "to_mm": [10 - CX, 225 - CY], "graduation_mm": 1}],
            "coin_circle": {"center_mm": [bx + 12 - CX, by - 4 - CY], "diameter_mm": 23.25, "label": "pièce de 1 €"},
            "print_check_bar": {"from_mm": [402 - CX, 100 - CY], "to_mm": [402 - CX, 200 - CY], "length_mm": 100}}
    (ICI / "feuille_orientation_A3.json").write_text(json.dumps(desc, indent=2, ensure_ascii=False))
    print(out)


def panneau():
    """Panneau d'orientation 1 m × 1 m (impression grand format, PVC). Même repère que la feuille A3."""
    PW = PH = 1000.0
    cx, cy, z, b, mk = 500.0, 500.0, 500.0, 100.0, 80.0
    h = z / 2
    out = ICI / "panneau_orientation_1m.pdf"
    c = canvas.Canvas(str(out), pagesize=(M(PW), M(PH)))
    c.setTitle("Panneau d'orientation 1 m - tri des photos par vue")
    for nom, pts in {
        "avant": [(-h, -h), (h, -h), (h + b, -h - b), (-h - b, -h - b)],
        "arriere": [(-h, h), (h, h), (h + b, h + b), (-h - b, h + b)],
        "gauche": [(-h, -h), (-h, h), (-h - b, h + b), (-h - b, -h - b)],
        "droite": [(h, -h), (h, h), (h + b, h + b), (h + b, -h - b)],
    }.items():
        p = c.beginPath()
        p.moveTo(M(cx + pts[0][0]), M(cy + pts[0][1]))
        for x, y in pts[1:]:
            p.lineTo(M(cx + x), M(cy + y))
        p.close()
        c.setFillColor(HexColor(COUL[nom]))
        c.setFillAlpha(0.18)
        c.drawPath(p, stroke=0, fill=1)
        c.setFillAlpha(1)
    c.setFillColor(white)
    c.rect(M(cx - h), M(cy - h), M(z), M(z), stroke=0, fill=1)
    for k in range(0, int(z) + 1, 10):
        fort = k % 50 == 0
        c.setStrokeColor(GRIS if fort else PALE)
        c.setLineWidth(0.8 if fort else 0.4)
        c.line(M(cx - h + k), M(cy - h), M(cx - h + k), M(cy + h))
        c.line(M(cx - h), M(cy - h + k), M(cx + h), M(cy - h + k))
    c.setStrokeColor(INK)
    c.setLineWidth(2.5)
    c.rect(M(cx - h), M(cy - h), M(z), M(z), stroke=1, fill=0)
    c.setLineWidth(1.5)
    c.circle(M(cx), M(cy), M(8), stroke=1, fill=0)
    texte(c, cx, cy - h + 12, "Posez l'objet ici, sa face avant tournée vers AVANT · quadrillage 10 mm, traits forts tous les 50 mm",
          20, GRIS, "Helvetica")
    texte(c, cx, cy - h - 62, "AVANT", 110, HexColor(COUL["avant"]))
    texte(c, cx, cy - h - 86, "le côté où vous vous tenez", 26, INK, "Helvetica")
    texte(c, cx, cy + h + 30, "ARRIÈRE", 110, HexColor(COUL["arriere"]))
    texte(c, cx - h - 30, cy, "GAUCHE", 110, HexColor(COUL["gauche"]), rot=90)
    texte(c, cx + h + 30, cy, "DROITE", 110, HexColor(COUL["droite"]), rot=-90)
    for sx, sy, lab in [(-1, -1, "3/4 avant-gauche"), (1, -1, "3/4 avant-droite"),
                        (-1, 1, "3/4 arrière-gauche"), (1, 1, "3/4 arrière-droite")]:
        c.setStrokeColor(INK)
        c.setLineWidth(2)
        c.line(M(cx + sx * h), M(cy + sy * h), M(cx + sx * (h + b + 6)), M(cy + sy * (h + b + 6)))
        texte(c, cx + sx * (h + b + 8), cy + sy * (h + b + 8) + (2 if sy > 0 else -9), lab, 28, INK,
              "Helvetica-Bold", ancre="g" if sx > 0 else "d")
    regle(c, 200, 22, 600, fs=14, k10=14)
    regle(c, 200, PH - 22, 600, fs=14, k10=-14)
    regle(c, 22, 200, 600, vertical=True, fs=14, k10=14)
    regle(c, PW - 22, 200, 600, vertical=True, fs=14, k10=-14)
    places = [(94, 20, PH - 20 - mk), (95, PW - 20 - mk, PH - 20 - mk), (96, 20, 20), (97, PW - 20 - mk, 20)]
    marqueurs = []
    for i, x, y in places:
        c.drawImage(marker_png(i, 600), M(x), M(y), M(mk), M(mk))
        texte(c, x + mk / 2, y + mk + 4 if y < cy else y - 10, f"repère {i} · 80 mm", 16, GRIS, "Helvetica")
        marqueurs.append({"id": i, "size_mm": mk, "center_mm": [round(x + mk / 2 - cx, 2), round(y + mk / 2 - cy, 2), 0.0],
                          "corners_mm": [[round(x - cx, 2), round(y + mk - cy, 2), 0.0],
                                         [round(x + mk - cx, 2), round(y + mk - cy, 2), 0.0],
                                         [round(x + mk - cx, 2), round(y - cy, 2), 0.0],
                                         [round(x - cx, 2), round(y - cy, 2), 0.0]]})
    # pièce de 1 € et barre de contrôle (200 mm) dans le coin bas droit de la bande AVANT
    c.setStrokeColor(INK)
    c.setLineWidth(1.2)
    c.circle(M(700), M(200), M(23.25 / 2), stroke=1, fill=0)
    texte(c, 720, 203, "Pièce de 1 €", 22, INK, "Helvetica-Bold", ancre="g")
    texte(c, 720, 187, "Ø 23,25 mm", 20, INK, "Helvetica", ancre="g")
    c.setFillColor(INK)
    c.rect(M(240), M(172), M(100), M(8), stroke=0, fill=1)
    c.rect(M(340), M(172), M(100), M(8), stroke=1, fill=0)
    texte(c, 240, 186, "Contrôle d'impression : cette barre doit mesurer 200 mm", 18, INK, "Helvetica", ancre="g")
    texte(c, PW - 30, 6, "photo-to-cad · panneau d'orientation 1 m · repère : origine au centre, X vers droite, "
          "Y vers arrière · marqueurs ArUco 5x5 n° 94 à 97", 14, GRIS, "Helvetica", ancre="d")
    c.showPage()
    c.save()
    desc = {"schema": "photo-to-cad/reference-sheet@1", "id": "orientation-1m", "page": "1000x1000 mm", "units": "mm",
            "frame": "origine au centre de la zone objet ; X vers DROITE, Y vers ARRIÈRE, Z vers le haut",
            "object_zone_mm": [-h, -h, h, h], "grid_mm": 10, "grid_major_mm": 50,
            "dictionary": "DICT_5X5_100", "markers": marqueurs,
            "rulers": [{"from_mm": [200 - cx, 22 - cy], "to_mm": [800 - cx, 22 - cy], "graduation_mm": 1},
                       {"from_mm": [200 - cx, PH - 22 - cy], "to_mm": [800 - cx, PH - 22 - cy], "graduation_mm": 1},
                       {"from_mm": [22 - cx, 200 - cy], "to_mm": [22 - cx, 800 - cy], "graduation_mm": 1},
                       {"from_mm": [PW - 22 - cx, 200 - cy], "to_mm": [PW - 22 - cx, 800 - cy], "graduation_mm": 1}],
            "coin_circle": {"center_mm": [700 - cx, 200 - cy], "diameter_mm": 23.25, "label": "pièce de 1 €"},
            "print_check_bar": {"from_mm": [240 - cx, 176 - cy], "to_mm": [440 - cx, 176 - cy], "length_mm": 200}}
    (ICI / "panneau_orientation_1m.json").write_text(json.dumps(desc, indent=2, ensure_ascii=False))
    print(out)


if __name__ == "__main__":
    main()
    panneau()
