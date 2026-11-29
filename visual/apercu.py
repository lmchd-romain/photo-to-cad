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
    for rad, col in ((sz.R + sz.gap, 60), (sz.R, 228)):     # jour sombre, puis liseré nu du plateau
        a = np.clip((rad - r) * ppm + 0.5, 0, 1)[..., None]
        floor[:] = (floor * (1 - a) + col * a).astype(np.uint8)
    for key in ("anneau", f"disque_{disk}"):
        im, (px0, py0, _, _) = raster(sheets[key], ppm)
        over(floor, im, int(round(cx + px0 * ppm)), int(round(cy + py0 * ppm)))
    return floor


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


if __name__ == "__main__":
    main()
