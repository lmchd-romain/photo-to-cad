#!/usr/bin/env python3
"""Aperçus PNG : plateau assemblé (plateau fixe + anneau + disque, vue de dessus) et boîte dépliée."""
from pathlib import Path

import cairosvg
import cv2
import numpy as np

import vsys
from validate import raster

HERE = Path(__file__).resolve().parent
OUT = HERE / "apercu"


def over(dst, src, x, y):
    h, w = src.shape[:2]
    a = src[..., 3:4].astype(np.float32) / 255
    roi = dst[y:y + h, x:x + w].astype(np.float32)
    dst[y:y + h, x:x + w] = (roi * (1 - a) + src[..., :3] * a).astype(np.uint8)


def plateau(sz, ppm, disk="bleu"):
    sheets, _ = vsys.build(sz)
    hide = lambda s: s
    floor, (x0, y0, sx, sy) = raster(sheets["plateau_fixe"], ppm, "white")
    floor = cv2.cvtColor(floor, cv2.COLOR_BGRA2BGR)
    cx, cy = int((sz.W / 2 - x0) / sx), int((sz.D / 2 - y0) / sy)
    yy, xx = np.mgrid[0:floor.shape[0], 0:floor.shape[1]]
    r = np.hypot(x0 + (xx + 0.5) * sx - sz.W / 2, y0 + (yy + 0.5) * sy - sz.D / 2)
    for rad, col in ((sz.R + sz.gap, 8), (sz.R, (25, 27, 28))):   # jour, puis corps du plateau (encre #1C1B19)
        a = np.clip((rad - r) * ppm + 0.5, 0, 1)[..., None]
        floor[:] = (floor * (1 - a) + np.array(col, np.float32) * a).astype(np.uint8)
    for key in ("anneau", f"disque_{disk}"):
        im, (px0, py0, _, _) = raster(sheets[key], ppm)
        over(floor, im, int(round(cx + px0 * ppm)), int(round(cy + py0 * ppm)))
    return floor


def depliee(sz, ppm, disk="bleu"):
    """Boîte dépliée : mur arrière rabattu en haut, mur de côté rabattu à gauche, plateau à θ = 0.
    Montre la trame continue d'une face à l'autre et entre le disque et le plateau fixe."""
    W, D, H = sz.W, sz.D, sz.H
    sheets, _ = vsys.build(sz)
    fl = plateau(sz, ppm, disk)
    o = int(round(vsys.PAD * ppm))
    fl = fl[o:o + int(round(D * ppm)), o:o + int(round(W * ppm))]
    walls = {}
    for key, w in (("arriere", W), ("cote", D)):
        sh = sheets[key]
        sh.view = (0, 0, w, H)
        im, _ = raster(sh, ppm, "white")
        walls[key] = cv2.cvtColor(im, cv2.COLOR_BGRA2BGR)
    h0, w0 = int(round(H * ppm)), int(round(H * ppm))
    canvas = np.full((h0 + fl.shape[0], w0 + fl.shape[1], 3), (247, 245, 243), np.uint8)   # papier #F3F5F7
    canvas[h0:, w0:] = fl
    b = walls["arriere"][:h0, :fl.shape[1]]
    canvas[h0 - b.shape[0]:h0, w0:w0 + b.shape[1]] = b
    # côté : feuille (x = Y, y = H - Z) -> dépliée (u = -Z, v = Y) : rotation de 90° (sens horaire inverse)
    c = cv2.rotate(walls["cote"], cv2.ROTATE_90_COUNTERCLOCKWISE)[:fl.shape[0], :w0]
    canvas[h0 + fl.shape[0] - c.shape[0]:h0 + fl.shape[0], w0 - c.shape[1]:w0] = c
    return canvas


def main():
    OUT.mkdir(exist_ok=True)
    for n, sz in vsys.SIZES.items():
        img = plateau(sz, 1200 / sz.W * 1.0 if n != "L" else 1400 / sz.W)
        cv2.imwrite(str(OUT / f"plateau_{n}.png"), img)
        sheets, _ = vsys.build(sz)
        for key in ("arriere", "cote", "disque_vert"):
            im, _ = raster(sheets[key], 4.0, "white")
            cv2.imwrite(str(OUT / f"{key}_{n}.png"), cv2.cvtColor(im, cv2.COLOR_BGRA2BGR))
        print(n)
    # zoom sur l'index avant (anneau, code, vernier), kit M
    sz = vsys.SIZES["M"]
    ppm = 14.0
    img = plateau(sz, ppm)
    cx, cy = (sz.W / 2 + 12) * ppm, (sz.D / 2 + 12) * ppm
    x0, x1 = int(cx - 45 * ppm), int(cx + 45 * ppm)
    y0, y1 = int(cy + 50 * ppm), int(cy + 100 * ppm)
    cv2.imwrite(str(OUT / "zoom_index_M.png"), img[y0:y1, x0:x1])
    cv2.imwrite(str(OUT / "boite_depliee_M.png"), depliee(sz, 3.0))


if __name__ == "__main__":
    main()
