#!/usr/bin/env python3
"""Rendu synthétique d'une séance de capture dans la boîte 3 faces, pour tester toute la chaîne.

Lancer de rayons simple (numpy) : les trois mires sont texturées à partir des vraies planches
ChArUco, l'objet est un bloc avec un bossage cylindrique et un trou traversant :

    bloc 90 x 60 x 40 mm, coin avant-gauche en (100, 60, 0)
    bossage Ø30 x 25 mm centré sur le dessus, trou Ø12 traversant le bossage et le bloc

La vérité terrain (géométrie, intrinsèques, pose de chaque vue) est écrite dans ``truth.json``.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from p2c.boards import build_rig, rig_boards  # noqa: E402

TEX_PX_MM = 8
OBJ = {"block_min": [100.0, 60.0, 0.0], "block_size": [90.0, 60.0, 40.0], "boss_d": 30.0, "boss_h": 25.0, "hole_d": 12.0}
W, H = 2000, 1500
F = 1650.0
K = np.array([[F, 0, W / 2 - 7], [0, F, H / 2 + 5], [0, 0, 1]])

# (id de vue, position caméra, point visé)
VIEWS = [
    ("face", (145, -330, 150), (145, 95, 45)),
    ("droite", (620, 95, 160), (145, 95, 40)),
    ("dessus", (150, 95, 520), (148, 100, 0)),
    ("iso-ad", (480, -240, 330), (145, 95, 30)),
    ("iso-ag", (-60, -300, 330), (145, 95, 30)),
    ("iso-ard", (500, 330, 380), (145, 95, 30)),
    ("face-haute", (60, -260, 400), (150, 110, 20)),
]


def look_at(c, target, up=(0, 0, 1)):
    c, target, up = map(lambda v: np.array(v, float), (c, target, up))
    z = target - c
    z /= np.linalg.norm(z)
    if abs(z @ up) > 0.98:
        up = np.array([0, 1.0, 0])
    x = np.cross(z, up)
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    R = np.vstack([x, y, z])
    return R, -R @ c


def board_textures(rig):
    tex = []
    for rb, b in zip(rig_boards(rig), rig["boards"]):
        w = int(b["squares_x"] * b["square_mm"] * TEX_PX_MM)
        h = int(b["squares_y"] * b["square_mm"] * TEX_PX_MM)
        img = rb.board.generateImage((w, h), marginSize=0, borderBits=1)
        tex.append((rb, b, img))
    return tex


def render(R, t, rig, tex, seed=0):
    rng = np.random.default_rng(seed)
    jj, ii = np.mgrid[0:H, 0:W].astype(np.float64)
    dirs_cam = np.stack([(ii + 0.5 - K[0, 2]) / F, (jj + 0.5 - K[1, 2]) / F, np.ones_like(ii)], -1).reshape(-1, 3)
    d = dirs_cam @ R  # R.T @ dir pour chaque ligne
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    c = -R.T @ t
    n = d.shape[0]
    best = np.full(n, np.inf)
    color = np.full((n, 3), 70.0)  # fond de scène gris
    bx, by, bz = 297.0, 210.0, 210.0

    def plane_hit(axis, value, lo, hi):
        k = "xyz".index(axis)
        with np.errstate(divide="ignore", invalid="ignore"):
            s = (value - c[k]) / d[:, k]
        p = c + s[:, None] * d
        ok = (s > 1e-6) & np.all(p >= np.array(lo) - 1e-9, axis=1) & np.all(p <= np.array(hi) + 1e-9, axis=1)
        return s, p, ok

    def paint(mask, s, col):
        m = mask & (s < best)
        best[m] = s[m]
        color[m] = col[m] if np.ndim(col) == 2 else col
        return m

    # parois de la boîte : papier blanc + mires
    walls = [("z", 0.0, [0, 0, 0], [bx, by, 0]), ("y", by, [0, by, 0], [bx, by, bz]), ("x", 0.0, [0, 0, 0], [0, by, bz])]
    for axis, val, lo, hi in walls:
        s, p, ok = plane_hit(axis, val, lo, hi)
        shade = {"z": 235, "y": 220, "x": 210}[axis]
        col = np.full((n, 3), float(shade))
        for rb, b, img in tex:
            Rb, tb = rb.R, rb.t
            if abs(Rb[:, 2]["xyz".index(axis)]) < 0.5 or abs((tb["xyz".index(axis)]) - val) > 1e-6:
                continue
            q = (p - tb) @ Rb  # coordonnées mire (u, v, w)
            u, v = q[:, 0], q[:, 1]
            bw, bh = b["squares_x"] * b["square_mm"], b["squares_y"] * b["square_mm"]
            inb = ok & (u >= 0) & (u < bw) & (v >= 0) & (v < bh)
            if inb.any():
                x = np.clip((u[inb] * TEX_PX_MM).astype(int), 0, img.shape[1] - 1)
                y = np.clip((v[inb] * TEX_PX_MM).astype(int), 0, img.shape[0] - 1)
                col[inb] = (img[y, x].astype(float) / 255 * (shade - 25) + 12)[:, None]
        paint(ok, s, col)

    # objet : bloc
    x0, y0, z0 = OBJ["block_min"]
    sx, sy, sz = OBJ["block_size"]
    cx, cy = x0 + sx / 2, y0 + sy / 2
    rh = OBJ["hole_d"] / 2
    faces = [("x", x0, [x0, y0, z0], [x0, y0 + sy, z0 + sz], (150, 120, 90)), ("x", x0 + sx, [x0 + sx, y0, z0], [x0 + sx, y0 + sy, z0 + sz], (140, 110, 80)),
             ("y", y0, [x0, y0, z0], [x0 + sx, y0, z0 + sz], (175, 140, 100)), ("y", y0 + sy, [x0, y0 + sy, z0], [x0 + sx, y0 + sy, z0 + sz], (120, 95, 70)),
             ("z", z0 + sz, [x0, y0, z0 + sz], [x0 + sx, y0 + sy, z0 + sz], (205, 170, 125))]
    for axis, val, lo, hi, col in faces:
        s, p, ok = plane_hit(axis, val, lo, hi)
        if axis == "z":
            rr = (p[:, 0] - cx) ** 2 + (p[:, 1] - cy) ** 2
            ok &= rr > (OBJ["boss_d"] / 2) ** 2
        paint(ok, s, np.array(col, float))
    # bossage : cylindre + dessus annulaire
    rb_ = OBJ["boss_d"] / 2
    zt = z0 + sz + OBJ["boss_h"]
    for r, inside, col in [(rb_, False, None), (rh, True, None)]:
        ox, oy = c[0] - cx, c[1] - cy
        a = d[:, 0] ** 2 + d[:, 1] ** 2
        bq = 2 * (ox * d[:, 0] + oy * d[:, 1])
        cq = ox ** 2 + oy ** 2 - r ** 2
        disc = bq ** 2 - 4 * a * cq
        okd = disc > 0
        sq = np.sqrt(np.where(okd, disc, 0))
        with np.errstate(divide="ignore", invalid="ignore"):
            s = (-bq + sq) / (2 * a) if inside else (-bq - sq) / (2 * a)
        p = c + s[:, None] * d
        zlo = 0.0 if inside else z0 + sz
        ok = okd & (s > 1e-6) & (p[:, 2] >= zlo) & (p[:, 2] <= zt)
        nx = (p[:, 0] - cx) / r
        ny = (p[:, 1] - cy) / r
        light = np.clip(0.55 + 0.45 * (-0.5 * nx - 0.8 * ny), 0.25, 1)
        if inside:
            light = np.clip(0.35 - 0.2 * p[:, 2] / zt, 0.08, 0.4)
        colc = np.stack([light * 190, light * 160, light * 120], -1)
        paint(ok, s, colc)
    s, p, ok = plane_hit("z", zt, [cx - rb_, cy - rb_, zt], [cx + rb_, cy + rb_, zt])
    rr = (p[:, 0] - cx) ** 2 + (p[:, 1] - cy) ** 2
    paint(ok & (rr <= rb_ ** 2) & (rr > rh ** 2), s, np.array((225, 190, 140), float))
    # le trou masque ce qui est derrière lui sur le dessus du bloc ; on le traite via le cylindre intérieur ci-dessus

    img = color.reshape(H, W, 3)
    # légère vignette + bruit + flou d'objectif
    vig = 1 - 0.18 * (((ii - W / 2) / W) ** 2 + ((jj - H / 2) / H) ** 2) * 2
    img = img * vig[..., None]
    img = cv2.GaussianBlur(img.astype(np.float32), (0, 0), 0.8)
    img += rng.normal(0, 2.0, img.shape)
    return np.clip(img, 0, 255).astype(np.uint8)


def truth_points():
    x0, y0, z0 = OBJ["block_min"]
    sx, sy, sz = OBJ["block_size"]
    pts = {}
    for i, X in enumerate([x0, x0 + sx]):
        for j, Y in enumerate([y0, y0 + sy]):
            for k, Z in enumerate([z0, z0 + sz]):
                pts[f"bloc_{'gd'[i]}{'av' if j == 0 else 'ar'}_{'bh'[k]}"] = [X, Y, Z]
    cx, cy = x0 + sx / 2, y0 + sy / 2
    zt = z0 + sz + OBJ["boss_h"]
    r = OBJ["boss_d"] / 2
    for name, ang in [("est", 0), ("ouest", 180), ("sud", 270), ("nord", 90)]:
        a = math.radians(ang)
        pts[f"bossage_haut_{name}"] = [cx + r * math.cos(a), cy + r * math.sin(a), zt]
    return pts


def main(out_dir: str = "demo/out/synthetic", views=None):
    out = Path(out_dir)
    (out / "photos").mkdir(parents=True, exist_ok=True)
    rig = build_rig("box-a4-30mm")
    tex = board_textures(rig)
    truth = {"K": K.tolist(), "size": [W, H], "object": OBJ, "points": truth_points(), "views": {}}
    for i, (vid, c, tgt) in enumerate(views or VIEWS):
        R, t = look_at(c, tgt)
        img = render(R, t, rig, tex, seed=i)
        name = f"photos/{i + 1:02d}_{vid}.jpg"
        cv2.imwrite(str(out / name), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
        truth["views"][vid] = {"file": name, "R": R.tolist(), "t": t.tolist(), "center": list(map(float, c))}
        print("rendu", name)
    (out / "truth.json").write_text(json.dumps(truth, indent=2))
    return out


if __name__ == "__main__":
    main(*sys.argv[1:])
