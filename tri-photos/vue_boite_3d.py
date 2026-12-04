"""Vue 3D de la boîte PVC montée (dessous + mur arrière + mur de côté), à partir des PDF d'impression.

Usage : python3 vue_boite_3d.py [gauche|droite|deux]  (deux = les 4 faces : les deux murs de côté montés)  -> boite_pvc_3d_<côté>.png
Repère de la boîte : X droite, Y fond, Z haut (mm), comme boite_pvc_1m.json.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

ICI = Path(__file__).parent
E = 0.0   # le dessin des murs commence au niveau du dessus du dessous (bandes de 19 mm cachées)
DPI = 72


def texture(pdf, page):
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["pdftoppm", "-r", str(DPI), "-png", "-f", str(page), "-l", str(page), str(pdf), f"{d}/t"], check=True)
        return Image.open(next(Path(d).glob("t*.png"))).convert("RGB")


def projeter(P, C, cible, f, W, H):
    fwd = (cible - C) / np.linalg.norm(cible - C)
    droite = np.cross(fwd, [0, 0, 1.0]); droite /= np.linalg.norm(droite)
    haut = np.cross(droite, fwd)
    d = P - C
    return (W / 2 + f * d @ droite / (d @ fwd), H / 2 - f * d @ haut / (d @ fwd))


def homographie(src, dst):
    """Coefficients PIL (sortie -> entrée) pour envoyer les 4 points src (texture) sur dst (image)."""
    A, b = [], []
    for (x, y), (u, v) in zip(dst, src):
        A += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        b += [u, v]
    return np.linalg.solve(np.array(A, float), np.array(b, float))


def main(cote="gauche"):
    W, H, S = 1600, 1200, 2                          # image finale, suréchantillonnage
    C = np.array([{"gauche": 900.0, "droite": -900.0}.get(cote, 0.0), -2300.0 if cote != "deux" else -2500.0, 1500.0])
    cible = np.array([0.0, 60.0, 400.0])
    f = 1950.0 * S
    toile = Image.new("RGB", (W * S, H * S), (238, 236, 232))
    # ombre portée douce sous la boîte
    sol = [projeter(np.array(p, float), C, cible, f, W * S, H * S) for p in
           [(-520, -520, -E), (520, -520, -E), (520, 520, -E), (-520, 520, -E)]]
    ombre = Image.new("L", toile.size, 0)
    ImageDraw.Draw(ombre).polygon([tuple(map(float, p)) for p in sol], fill=120)
    ombre = ombre.filter(ImageFilter.GaussianBlur(40 * S))
    toile.paste((150, 146, 140), (0, 0), ombre)

    G = [(-500, -500, 1000 - E), (-500, 500, 1000 - E), (-500, 500, -E), (-500, -500, -E)]
    D = [(500, 500, 1000 - E), (500, -500, 1000 - E), (500, -500, -E), (500, 500, -E)]
    panneaux = [
        # (pdf, page, coins monde dans l'ordre haut-gauche, haut-droit, bas-droit, bas-gauche de la texture, luminosité)
        ("mur_arriere_1m.pdf", 1, [(-500, 500, 1000 - E), (500, 500, 1000 - E), (500, 500, -E), (-500, 500, -E)], 0.93),
    ] + ([("mur_cote_1m.pdf", 1, G, 0.86)] if cote in ("gauche", "deux") else []) \
      + ([("mur_cote_1m.pdf", 2, D, 0.86)] if cote in ("droite", "deux") else []) + [
        ("panneau_orientation_1m.pdf", 1, [(-500, 500, 0), (500, 500, 0), (500, -500, 0), (-500, -500, 0)], 1.0),
    ]
    for pdf, page, coins, lum in panneaux:
        tex = ImageEnhance.Brightness(texture(ICI / pdf, page)).enhance(lum)
        w, h = tex.size
        dst = [projeter(np.array(p, float), C, cible, f, W * S, H * S) for p in coins]
        k = homographie([(0, 0), (w, 0), (w, h), (0, h)], dst)
        img = tex.transform(toile.size, Image.PERSPECTIVE, tuple(k), Image.BICUBIC)
        masque = Image.new("L", toile.size, 0)
        ImageDraw.Draw(masque).polygon([tuple(map(float, p)) for p in dst], fill=255)
        toile.paste(img, (0, 0), masque)
        # tranche du PVC (trait sombre sur les bords)
        ImageDraw.Draw(toile).line([tuple(map(float, p)) for p in dst + dst[:1]], fill=(120, 118, 114), width=2 * S)
    out = ICI / f"boite_pvc_3d_{cote}.png"
    toile.resize((W, H), Image.LANCZOS).save(out)
    print(out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "gauche")
