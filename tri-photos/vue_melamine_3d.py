"""Vue 3D de la boîte mélaminé 600 telle que dans le STEP de Romain, avec les faces imprimées découpées dans
melamine_60cm/impression_visuel.pdf (contrôle du calage). Repère du STEP, mm."""
import subprocess, tempfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance
from boite_melamine import PIECES, placer, SORTIE
from vue_boite_3d import projeter, homographie

DPI = 60
W_, H_ = placer()
with tempfile.TemporaryDirectory() as d:
    subprocess.run(["pdftoppm", "-r", str(DPI), "-png", str(SORTIE / "impression_visuel.pdf"), f"{d}/v"], check=True)
    tex = Image.open(next(Path(d).glob("v*.png"))).convert("RGB")
k = tex.width / W_
# faces imprimées dans le STEP : coins haut-gauche, haut-droit, bas-droit, bas-gauche (vus côté imprimé)
FACES = {"mur de côté (gauche)": [(19, 0, 619), (19, 600, 619), (19, 600, 0), (19, 0, 0)],
         "dessous": [(19, 600, 19), (619, 600, 19), (619, 0, 19), (19, 0, 19)],
         "mur arrière": [(0, 600, 619), (619, 600, 619), (619, 600, 0), (0, 600, 0)]}
LUM = {"mur de côté (gauche)": 0.88, "dessous": 1.0, "mur arrière": 0.94}
W, H, S = 1400, 1100, 2
C = np.array([1500.0, -1300.0, 1100.0]); cible = np.array([300.0, 330.0, 230.0]); f = 1500.0 * S
toile = Image.new("RGB", (W * S, H * S), (238, 236, 232))
P = lambda p: projeter(np.array(p, float), C, cible, f, W * S, H * S)
# chants et dos des panneaux (gris clair) d'après le STEP
blocs = [((19, 0, 0), (619, 600, 19)), ((0, 0, 0), (19, 600, 619)), ((0, 600, 0), (619, 619, 619))]
for (x0, y0, z0), (x1, y1, z1) in blocs:
    for q in ([(x0, y0, z1), (x1, y0, z1), (x1, y0, z0), (x0, y0, z0)], [(x1, y0, z1), (x1, y1, z1), (x1, y1, z0), (x1, y0, z0)],
              [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]):
        ImageDraw.Draw(toile).polygon([tuple(map(float, P(p))) for p in q], fill=(225, 224, 220), outline=(150, 150, 150))
for p in PIECES:                                   # du fond vers l'avant
    pass
for nom in ["mur arrière", "mur de côté (gauche)", "dessous"]:
    p = next(q for q in PIECES if q["nom"] == nom)
    x, y, w, h = p["face"]
    crop = tex.crop((round(x * k), round(tex.height - (y + h) * k), round((x + w) * k), round(tex.height - y * k)))
    crop = ImageEnhance.Brightness(crop).enhance(LUM[nom])
    dst = [P(q) for q in FACES[nom]]
    cw, ch = crop.size
    img = crop.transform(toile.size, Image.PERSPECTIVE, tuple(homographie([(0, 0), (cw, 0), (cw, ch), (0, ch)], dst)), Image.BICUBIC)
    m = Image.new("L", toile.size, 0); ImageDraw.Draw(m).polygon([tuple(map(float, q)) for q in dst], fill=255)
    toile.paste(img, (0, 0), m)
# le dessous cache le bas des murs, et le mur de côté cache le bord gauche du mur arrière : redessiner les chants avant
for (x0, y0, z0), (x1, y1, z1) in blocs[:2]:
    for q in ([(x0, y0, z1), (x1, y0, z1), (x1, y0, z0), (x0, y0, z0)],):
        ImageDraw.Draw(toile).polygon([tuple(map(float, P(p))) for p in q], fill=(225, 224, 220), outline=(150, 150, 150))
ImageDraw.Draw(toile).polygon([tuple(map(float, P(p))) for p in [(619, 0, 19), (619, 600, 19), (619, 600, 0), (619, 0, 0)]], fill=(215, 214, 210), outline=(150, 150, 150))
toile.resize((W, H), Image.LANCZOS).save(SORTIE / "vue_3d.png")
print(SORTIE / "vue_3d.png")
