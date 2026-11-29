#!/usr/bin/env python3
"""Génère les planches ChArUco imprimables (PDF) et le fichier de configuration boards.json.

Planches produites (dossier boards/pdf/) :
  - box_fond_A4.pdf, box_arriere_A4.pdf, box_cote_A4.pdf : les 3 faces de la boîte de capture
  - sheet_A3_40mm.pdf : une mire simple au format A3
  - box_plan.pdf : plan de fabrication et repère de la boîte

Chaque face de la boîte utilise une plage d'identifiants ArUco distincte, ce qui permet
de savoir sur quelle face on se trouve et de tout exprimer dans un seul repère 3D.

Usage : python boards/generate_boards.py   (dépendances : opencv-contrib-python, reportlab, numpy)
"""
import io
import json
from pathlib import Path

import cv2
import numpy as np
from reportlab.lib.pagesizes import A3, A4, landscape, portrait
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

HERE = Path(__file__).resolve().parent
OUT = HERE / "pdf"
DICT_NAME = "DICT_5X5_100"
PX_PER_MM = 20  # résolution de rendu de la mire (508 dpi), alignée sur les cases

# Repère de la boîte (mm), main droite : origine au coin intérieur avant-gauche du fond,
# X vers la droite le long de l'arrière, Y vers l'arrière, Z vers le haut.
# Dimensions intérieures : 297 (X) x 210 (Y) x 210 (Z).
BOX = {"inner_mm": [297, 210, 210]}

# Chaque mire : repère OpenCV (u vers la droite, v vers le bas sur le papier, normale vers l'arrière du papier).
# R : colonnes = directions de u, v, w=u×v dans le repère boîte ; t : position du coin haut-gauche de la mire.
BOARDS = [
    {
        "id": "fond", "label": "Fond", "page": "A4", "orientation": "landscape",
        "squares_x": 9, "squares_y": 6, "square_mm": 30.0, "marker_mm": 22.0, "first_id": 0,
        "offset_mm": [13.5, 15.0],  # position du coin haut-gauche de la mire sur la feuille
        "pose_in_box": {"R": [[1, 0, 0], [0, -1, 0], [0, 0, -1]], "t_mm": [13.5, 195.0, 0.0]},
        "placement": "À plat dans le fond, bord haut de la feuille contre la paroi arrière.",
    },
    {
        "id": "arriere", "label": "Arrière", "page": "A4", "orientation": "landscape",
        "squares_x": 9, "squares_y": 6, "square_mm": 30.0, "marker_mm": 22.0, "first_id": 27,
        "offset_mm": [13.5, 15.0],
        "pose_in_box": {"R": [[1, 0, 0], [0, 0, 1], [0, -1, 0]], "t_mm": [13.5, 210.0, 195.0]},
        "placement": "Sur la paroi arrière, bord bas de la feuille au ras du fond.",
    },
    {
        "id": "cote", "label": "Côté gauche", "page": "A4", "orientation": "portrait",
        "squares_x": 6, "squares_y": 6, "square_mm": 30.0, "marker_mm": 22.0, "first_id": 54,
        "offset_mm": [15.0, 15.0], "trim_mm": [210, 210],
        "pose_in_box": {"R": [[0, 0, -1], [1, 0, 0], [0, -1, 0]], "t_mm": [0.0, 15.0, 195.0]},
        "placement": "Sur la paroi gauche (vue de face), feuille coupée à 210 x 210, bord bas au ras du fond, bord droit contre l'arrière.",
    },
    {
        "id": "sheet-a3-40mm", "label": "Mire A3", "page": "A3", "orientation": "landscape",
        "squares_x": 9, "squares_y": 6, "square_mm": 40.0, "marker_mm": 30.0, "first_id": 0,
        "offset_mm": [30.0, 28.5], "pose_in_box": None,
        "placement": "Mire simple à poser à plat. Partage les identifiants du fond : ne pas mélanger les deux sur une même photo.",
    },
]
# Note : pour la face « côté », R est donné ligne par ligne : u -> +Y, v -> -Z, w -> -X.


def make_board(b):
    d = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, DICT_NAME))
    n = (b["squares_x"] * b["squares_y"]) // 2
    ids = np.arange(b["first_id"], b["first_id"] + n, dtype=np.int32)
    board = cv2.aruco.CharucoBoard((b["squares_x"], b["squares_y"]), b["square_mm"], b["marker_mm"], d, ids)
    board.setLegacyPattern(False)
    return board, d, ids


def render(board, b):
    w = int(round(b["squares_x"] * b["square_mm"] * PX_PER_MM))
    h = int(round(b["squares_y"] * b["square_mm"] * PX_PER_MM))
    img = board.generateImage((w, h), marginSize=0, borderBits=1)
    return img


def check_detection(board, img):
    det = cv2.aruco.CharucoDetector(board)
    small = cv2.resize(img, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
    small = cv2.copyMakeBorder(small, 60, 60, 60, 60, cv2.BORDER_CONSTANT, value=255)
    corners, cids, mcorners, mids = det.detectBoard(small)
    nc = 0 if cids is None else len(cids)
    expected = (board.getChessboardSize()[0] - 1) * (board.getChessboardSize()[1] - 1)
    return nc, expected


def page_size(b):
    size = A4 if b["page"] == "A4" else A3
    return landscape(size) if b["orientation"] == "landscape" else portrait(size)


def scale_bar(c, x, y):
    """Règle de 100 mm graduée tous les 10 mm, pour vérifier l'échelle d'impression."""
    c.setLineWidth(0.6)
    c.line(x, y, x + 100 * mm, y)
    for i in range(11):
        hgt = 2.5 * mm if i % 5 == 0 else 1.5 * mm
        c.line(x + i * 10 * mm, y, x + i * 10 * mm, y + hgt)
    c.setFont("Helvetica", 6)
    c.drawString(x + 101.5 * mm, y, "100 mm")


def draw_board_pdf(b, img, path):
    W, H = page_size(b)
    c = canvas.Canvas(str(path), pagesize=(W, H))
    c.setTitle(f"Mire ChArUco - {b['label']}")
    bw, bh = b["squares_x"] * b["square_mm"] * mm, b["squares_y"] * b["square_mm"] * mm
    ox, oy = b["offset_mm"][0] * mm, b["offset_mm"][1] * mm
    buf = io.BytesIO()
    ok, png = cv2.imencode(".png", img, [cv2.IMWRITE_PNG_BILEVEL, 1])
    buf.write(png.tobytes()); buf.seek(0)
    c.drawImage(ImageReader(buf), ox, H - oy - bh, width=bw, height=bh)

    # Repères de coupe pour la face « côté » (feuille ramenée à 210 x 210)
    if b.get("trim_mm"):
        tw, th = b["trim_mm"][0] * mm, b["trim_mm"][1] * mm
        c.setDash(3, 2); c.setLineWidth(0.5)
        c.line(0, H - th, tw, H - th)
        c.setDash()
        c.setFont("Helvetica", 7)
        c.drawString(4 * mm, H - th - 4 * mm, "- - Couper ici : panneau 210 x 210 mm")

    n_ids = (b["squares_x"] * b["squares_y"]) // 2
    txt = (f"{b['label'].upper()}  ·  ChArUco {b['squares_x']}x{b['squares_y']}  ·  case {b['square_mm']:g} mm  ·  "
           f"marqueur {b['marker_mm']:g} mm  ·  {DICT_NAME}  ·  IDs {b['first_id']}-{b['first_id'] + n_ids - 1}")
    c.setFont("Helvetica-Bold", 7.5)
    c.drawString(ox, H - oy + 4 * mm, txt)
    # Pied : consigne d'impression + règle
    foot_y = H - oy - bh - 6 * mm
    if b.get("trim_mm"):
        foot_y = H - b["trim_mm"][1] * mm - 14 * mm
    c.setFont("Helvetica", 7)
    c.drawString(ox, foot_y, "Imprimer en TAILLE RÉELLE (100 %), sans « ajuster à la page ». Vérifier la règle :")
    if W - ox - 112 * mm >= 115 * mm:
        scale_bar(c, ox + 112 * mm, foot_y)
        c.drawString(ox, foot_y - 3.5 * mm, "Papier mat de préférence. Coller bien à plat (colle en bombe), sans bulle. photo-to-cad")
    else:
        scale_bar(c, ox, foot_y - 8 * mm)
        c.drawString(ox, foot_y - 14 * mm, "Papier mat de préférence. Coller bien à plat (colle en bombe), sans bulle. photo-to-cad")
    c.showPage(); c.save()


def iso(p, s=0.55):
    """Projection cavalière simple : X à droite, Y en fuite à 30°, Z en haut."""
    x, y, z = p
    return (x + y * s * 0.866, z + y * s * 0.5)


def draw_plan(path):
    W, H = landscape(A4)
    c = canvas.Canvas(str(path), pagesize=(W, H))
    c.setTitle("Boîte de capture 3 faces - plan")
    c.setFont("Helvetica-Bold", 16)
    c.drawString(15 * mm, H - 18 * mm, "Boîte de capture ChArUco à 3 faces")
    c.setFont("Helvetica", 9)
    c.drawString(15 * mm, H - 24 * mm, "Fond + arrière + côté gauche. Dimensions intérieures 297 x 210 x 210 mm (une feuille A4 par face).")

    # Schéma en perspective cavalière
    S = 0.34 * mm
    O = (25 * mm, 45 * mm)
    def P(p):
        u, v = iso(p)
        return O[0] + u * S, O[1] + v * S
    def poly(pts, fill):
        path = c.beginPath(); x, y = P(pts[0]); path.moveTo(x, y)
        for q in pts[1:]:
            x, y = P(q); path.lineTo(x, y)
        path.close(); c.setFillGray(fill); c.drawPath(path, fill=1, stroke=1)
    c.setLineWidth(0.8)
    poly([(0, 210, 0), (297, 210, 0), (297, 210, 210), (0, 210, 210)], 0.86)  # arrière
    poly([(0, 0, 0), (0, 210, 0), (0, 210, 210), (0, 0, 210)], 0.78)          # côté gauche
    poly([(0, 0, 0), (297, 0, 0), (297, 210, 0), (0, 210, 0)], 0.94)          # fond
    c.setFillGray(0)
    c.setFont("Helvetica-Bold", 9)
    for label, p in [("FOND (IDs 0-26)", (150, 80, 0)), ("ARRIÈRE (IDs 27-53)", (150, 210, 120)), ("CÔTÉ (54-71)", (0, 100, 140))]:
        x, y = P(p); c.drawCentredString(x, y, label)
    # axes
    c.setStrokeColorRGB(0.85, 0.35, 0.1); c.setFillColorRGB(0.85, 0.35, 0.1); c.setLineWidth(1.4)
    for name, v in [("X", (80, 0, 0)), ("Y", (0, 80, 0)), ("Z", (0, 0, 80))]:
        x0, y0 = P((0, 0, 0)); x1, y1 = P(v); c.line(x0, y0, x1, y1); c.drawString(x1 + 2, y1 + 2, name)
    x0, y0 = P((0, 0, 0)); c.drawString(x0 - 14, y0 - 10, "O")
    c.setStrokeGray(0); c.setFillGray(0); c.setLineWidth(0.5)
    c.setFont("Helvetica", 8)
    c.drawString(O[0], 22 * mm, "Repère boîte (mm) : origine O au coin intérieur avant-gauche du fond, X vers la droite, Y vers l'arrière, Z vers le haut.")
    c.drawString(O[0], 18 * mm, "L'objet est posé sur le fond, l'observateur est devant (côté Y = 0).")

    # Débit et montage
    x = 182 * mm; y = H - 40 * mm
    def line(t, bold=False, dy=4.6 * mm, size=8.5):
        nonlocal y
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size); c.drawString(x, y, t); y -= dy
    line("Matériel", True, size=10)
    line("• Carton plume ou contreplaqué, épaisseur e (ex. 5 mm)")
    line("• Les 3 planches imprimées à 100 %, colle en bombe")
    line("• 2 équerres ou ruban adhésif toilé pour les angles")
    y -= 2 * mm
    line("Débit des panneaux", True, size=10)
    line("• Fond : 297 x 210 mm")
    line("• Arrière : 297 x (210 + e) mm, posé derrière le fond")
    line("• Côté : (210 + e) x (210 + e) mm, posé à gauche,")
    line("   il couvre la tranche du fond et celle de l'arrière")
    y -= 2 * mm
    line("Montage", True, size=10)
    line("1. Coller chaque planche sur sa face intérieure, à fleur")
    line("   des arêtes intérieures (voir consigne sur chaque feuille).")
    line("2. Assembler en équerre : arrière et côté reposent sur la table,")
    line("   le fond vient entre eux. Vérifier les angles à 90°.")
    line("3. Éclairage diffus, pas de reflet sur les marqueurs.")
    y -= 2 * mm
    line("Utilisation", True, size=10)
    line("• Objet au centre du fond. Toujours garder 2 faces visibles")
    line("   si possible : la pose est alors très stable.")
    line("• Les positions des mires sont dans boards.json (valeurs")
    line("   nominales). Une calibration photo de la boîte corrige")
    line("   les décalages de collage au millimètre près.")
    c.showPage(); c.save()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cfg = {"schema": "photo-to-cad/boards@1", "dictionary": DICT_NAME, "legacy_pattern": False,
           "units": "mm", "box": {**BOX, "frame": "origine coin intérieur avant-gauche du fond ; X droite, Y arrière, Z haut",
                                  "faces": ["fond", "arriere", "cote"]}, "boards": []}
    names = {"fond": "box_fond_A4.pdf", "arriere": "box_arriere_A4.pdf", "cote": "box_cote_A4.pdf", "sheet-a3-40mm": "sheet_A3_40mm.pdf"}
    for b in BOARDS:
        board, d, ids = make_board(b)
        img = render(board, b)
        nc, exp = check_detection(board, img)
        print(f"{b['id']:>14}: {nc}/{exp} coins ChArUco détectés sur le rendu")
        assert nc == exp, "détection incomplète"
        draw_board_pdf(b, img, OUT / names[b["id"]])
        entry = {k: b[k] for k in ("id", "label", "page", "orientation", "squares_x", "squares_y", "square_mm", "marker_mm", "offset_mm", "placement")}
        entry["ids"] = [int(ids[0]), int(ids[-1])]
        entry["pdf"] = f"pdf/{names[b['id']]}"
        entry["pose_in_box"] = b["pose_in_box"]
        cfg["boards"].append(entry)
    # Contrôle : les faces de la boîte ont des identifiants disjoints
    used = [set(range(e["ids"][0], e["ids"][1] + 1)) for e in cfg["boards"] if e["pose_in_box"]]
    assert not (used[0] & used[1] or used[0] & used[2] or used[1] & used[2])
    # Contrôle géométrique : chaque mire tient dans sa face et R est une rotation directe
    for e in cfg["boards"]:
        if not e["pose_in_box"]:
            continue
        R = np.array(e["pose_in_box"]["R"], float); t = np.array(e["pose_in_box"]["t_mm"], float)
        assert np.allclose(R.T @ R, np.eye(3)) and np.isclose(np.linalg.det(R), 1)
        w, h = e["squares_x"] * e["square_mm"], e["squares_y"] * e["square_mm"]
        for u, v in [(0, 0), (w, 0), (0, h), (w, h)]:
            p = R @ np.array([u, v, 0]) + t
            assert np.all(p >= -1e-6) and np.all(p <= np.array(BOX["inner_mm"]) + 1e-6), (e["id"], p)
    cfg["box"]["plan_pdf"] = "pdf/box_plan.pdf"
    (HERE / "boards.json").write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
    draw_plan(OUT / "box_plan.pdf")
    print("OK ->", OUT)


if __name__ == "__main__":
    main()
