import sys, cv2, numpy as np
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
import vsys
from validate import raster
out = sys.argv[1]
for name in sys.argv[2:]:
    sz = vsys.SIZES[name]
    sheets, _ = vsys.build(sz)
    ppm = 2048 / sz.W
    f = sheets["plateau_fixe"]; f.view = (0, 0, sz.W, sz.D)
    im, _ = raster(f, ppm, "white")
    im = cv2.cvtColor(im, cv2.COLOR_BGR2BGRA) if im.shape[2] == 3 else im.copy()
    h, w = im.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.hypot((xx + .5) / ppm - sz.W / 2, (yy + .5) / ppm - sz.D / 2)
    im[..., 3] = np.where(r < sz.R + sz.gap, 0, 255)
    cv2.imwrite(f"{out}/floor_{name}.png", im)
    for face in ("arriere", "cote"):
        s = sheets[face]; s.view = (0, 0, sz.W, sz.H)
        im, _ = raster(s, ppm, "white")
        cv2.imwrite(f"{out}/{face}_{name}.png", im)
    R = sz.R
    ppm2 = 2048 / (2 * R)
    base = np.zeros((2048, 2048, 4), np.float32)
    yy, xx = np.mgrid[0:2048, 0:2048]
    rr = np.hypot((xx + .5) / ppm2 - R, (yy + .5) / ppm2 - R)
    base[rr <= R] = (28, 22, 18, 255)
    for key in ("anneau", "disque_bleu"):
        s = sheets[key]; s.view = (-R, -R, 2 * R, 2 * R)
        im, _ = raster(s, ppm2)
        a = im[..., 3:4].astype(np.float32) / 255
        base[..., :3] = base[..., :3] * (1 - a) + im[..., :3] * a
    cv2.imwrite(f"{out}/platter_{name}.png", base.astype(np.uint8))
    print(name)
