#!/usr/bin/env python3
"""Validation du système visuel sur rendus synthétiques.

Pour chaque taille : on rend la boîte (plateau fixe, murs, plateau tournant à un angle θ connu,
objet cylindrique au centre) vue par une caméra virtuelle de téléphone, on dégrade l'image
(flou, gradient d'éclairage, bruit, JPEG), puis on mesure avec OpenCV :
  1. lecture du motif Tangify codé (fenêtres 4 × 4) et identification automatique de la taille du kit ;
  2. pose de la caméra dans le repère boîte (coins de cases du motif, affinés, sur les faces fixes) ;
  3. angle du plateau par le motif ton sur ton du disque (méthode A) ;
  4. angle du plateau par l'anneau seul, code absolu + phase des graduations (méthode B) ;
  5. segmentation de l'objet sur le disque de pose (bleu ou vert).

Usage : python visual/validate.py [--sizes S M L] [--n 12] [--res 2000]
Sortie : visual/validation/results.json, résumé imprimé, images annotées dans visual/validation/.
"""
import argparse
import json
import math
from pathlib import Path

import cairosvg
import cv2
import numpy as np

import vsys
from motif import champ as MCH, lecteur as ML

HERE = Path(__file__).resolve().parent
OUT = HERE / "validation"
TEX_PPM = 8.0   # px/mm des textures


# ----------------------------------------------------------------------------- textures
def raster(sheet, ppm, bg=None):
    x0, y0, w, h = sheet.view
    png = cairosvg.svg2png(bytestring=sheet.svg().replace('<g id="decoupe"', '<g id="decoupe" display="none"')
                           .encode(), output_width=int(round(w * ppm)), output_height=int(round(h * ppm)),
                           background_color=bg)
    img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED)
    return img, (x0, y0, w / img.shape[1], h / img.shape[0])   # (x0, y0, mm/px x, mm/px y)


TEST_SERIAL = 482913


def textures(sz, disk):
    import dataclasses
    sheets, kit = vsys.build(dataclasses.replace(sz, serial=TEST_SERIAL))
    kit = json.loads(json.dumps(kit, default=float))   # comme le lirait la chaîne de mesure
    tex = {}
    for face in ("plateau_fixe", "arriere", "cote"):
        img, geo = raster(sheets[face], TEX_PPM, "white")
        img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
        if face == "plateau_fixe":     # trou : ombre sous le plateau tournant
            x0, y0, sx, sy = geo
            c = ((sz.W / 2 - x0) / sx, (sz.D / 2 - y0) / sy)
            cv2.circle(img, (int(c[0]), int(c[1])), int((sz.R + sz.gap) / sx), (40, 40, 40), -1, cv2.LINE_AA)
        tex[face] = (img, geo)
    ring, geo = raster(sheets["anneau"], TEX_PPM * 1.5)
    dsk, _ = raster(sheets[f"disque_{disk}"], TEX_PPM * 1.5)
    h, w = ring.shape[:2]
    x0, y0, sx, sy = geo
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.hypot(x0 + (xx + 0.5) * sx, y0 + (yy + 0.5) * sy)
    base = np.zeros((h, w, 4), np.float32)
    base[r <= sz.R] = (27, 29, 29, 255)           # corps du plateau, encre #1D1D1B (BGR)
    for layer in (ring, dsk):
        a = layer[..., 3:4].astype(np.float32) / 255
        base[..., :3] = base[..., :3] * (1 - a) + layer[..., :3] * a
        base[..., 3:4] = np.maximum(base[..., 3:4], layer[..., 3:4])
    tex["plateau"] = (base.astype(np.uint8), geo)
    return tex, kit


# ----------------------------------------------------------------------------- géométrie
def face_affine(face, sz, theta=0.0, pert=None):
    """Matrice 4x3 : [u, v, 1] (coordonnées feuille mm) -> point boîte homogène."""
    W, D, H = sz.W, sz.D, sz.H
    if face == "plateau_fixe":
        A = [[1, 0, 0], [0, -1, D], [0, 0, 0]]
    elif face == "arriere":
        A = [[1, 0, 0], [0, 0, D], [0, -1, H]]
    elif face == "cote":
        A = [[0, 0, 0], [1, 0, 0], [0, -1, H]]
    else:   # plateau tournant : centre + Rtilt·Rz(θ)·(x, -y, 0) + h
        dx, dy, tx, ty = pert or (0, 0, 0, 0)
        c, s = math.cos(theta), math.sin(theta)
        Rz = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        Rt_, _ = cv2.Rodrigues(np.array([math.radians(tx), math.radians(ty), 0.0]))
        M = Rt_ @ Rz @ np.array([[1, 0], [0, -1], [0, 0]], float)
        A = np.c_[M, [W / 2 + dx, D / 2 + dy, sz.platter_h]]
    return np.vstack([np.array(A, float), [0, 0, 1]])


def look_at(eye, target):
    f = target - eye
    f /= np.linalg.norm(f)
    up = np.array([0, 0, 1.0])
    r = np.cross(f, up)
    r /= np.linalg.norm(r)
    d = np.cross(f, r)            # axe y caméra vers le bas de l'image
    R = np.vstack([r, d, f])
    return R, -R @ eye


def project(K, R, t, P):
    P = np.atleast_2d(P)
    c = (R @ P.T).T + t
    uv = (K @ c.T).T
    return uv[:, :2] / uv[:, 2:3], c[:, 2]


# ----------------------------------------------------------------------------- rendu
def render(sz, tex, K, R, t, size, theta, obj, ss=2, rng=None, pert=None):
    Wi, Hi = size
    Ks = K.copy()
    Ks[:2] *= ss
    out = np.full((Hi * ss, Wi * ss, 3), 25, np.float32)
    Rt = np.hstack([R, t[:, None]])
    eye = -R.T @ t
    normals = {"plateau_fixe": [0, 0, 1], "arriere": [0, -1, 0], "cote": [1, 0, 0]}
    for face in ("arriere", "cote", "plateau_fixe", "plateau"):
        img, (x0, y0, sx, sy) = tex[face]
        if face != "plateau":
            pt = {"plateau_fixe": [0, 0, 0], "arriere": [0, sz.D, 0], "cote": [0, 0, 0]}[face]
            if np.dot(np.array(normals[face]), eye - np.array(pt)) <= 0:
                continue
        T = np.array([[sx, 0, x0 + 0.5 * sx], [0, sy, y0 + 0.5 * sy], [0, 0, 1]])
        Hm = Ks @ Rt @ face_affine(face, sz, theta, pert) @ T
        if img.shape[2] == 4:
            warped = cv2.warpPerspective(img, Hm, (Wi * ss, Hi * ss), flags=cv2.INTER_LINEAR,
                                         borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
            a = warped[..., 3:4].astype(np.float32) / 255
            out = out * (1 - a) + warped[..., :3] * a
        else:
            m = cv2.warpPerspective(np.full(img.shape[:2], 255, np.uint8), Hm, (Wi * ss, Hi * ss))
            warped = cv2.warpPerspective(img, Hm, (Wi * ss, Hi * ss), flags=cv2.INTER_LINEAR)
            a = (m.astype(np.float32) / 255)[..., None]
            out = out * (1 - a) + warped * a
    # tranche du plateau tournant (5 mm), dessinée sous le dessus : on la peint avant ? -> approximée
    # objet : cylindre au centre du plateau
    gt = np.zeros((Hi * ss, Wi * ss), np.uint8)
    if obj:
        r_o, h_o, col = obj
        cx, cy, z0 = sz.W / 2, sz.D / 2, sz.platter_h
        a = np.linspace(0, 2 * np.pi, 180, endpoint=False)
        bot = np.stack([cx + r_o * np.cos(a), cy + r_o * np.sin(a), np.full_like(a, z0)], 1)
        top = bot + [0, 0, h_o]
        uvb, _ = project(Ks, R, t, bot)
        uvt, _ = project(Ks, R, t, top)
        hull = cv2.convexHull(np.vstack([uvb, uvt]).astype(np.float32)).astype(np.int32)
        cv2.fillPoly(gt, [hull], 255, cv2.LINE_AA)
        side = np.array(col, np.float32)
        a_ = (gt.astype(np.float32) / 255)[..., None]
        # ombrage latéral simple : gradient horizontal sur le flanc
        xs = np.linspace(0.75, 1.1, Wi * ss)[None, :, None]
        out = out * (1 - a_) + np.clip(side * xs, 0, 255) * a_
        topm = np.zeros_like(gt)
        cv2.fillPoly(topm, [uvt.astype(np.int32)], 255, cv2.LINE_AA)
        a_ = (topm.astype(np.float32) / 255)[..., None] * (1 if eye[2] > z0 + h_o else 0)
        out = out * (1 - a_) + np.clip(side * 1.12, 0, 255) * a_
    out = cv2.resize(out, (Wi, Hi), interpolation=cv2.INTER_AREA)
    gt = cv2.resize(gt, (Wi, Hi), interpolation=cv2.INTER_AREA) > 127
    # dégradations : éclairage non uniforme, flou de mise au point, bruit capteur, JPEG
    rng = rng or np.random.default_rng(0)
    yy, xx = np.mgrid[0:Hi, 0:Wi].astype(np.float32)
    gx, gy = rng.uniform(-0.25, 0.25, 2)
    light = 0.92 + gx * (xx / Wi - 0.5) + gy * (yy / Hi - 0.5) \
        - 0.18 * (((xx / Wi - 0.5) ** 2 + (yy / Hi - 0.5) ** 2))
    out = out * light[..., None]
    out = cv2.GaussianBlur(out, (0, 0), 0.9)
    out += rng.normal(0, 2.5, out.shape)
    out = np.clip(out, 0, 255).astype(np.uint8)
    ok, jpg = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 88])
    return cv2.imdecode(jpg, cv2.IMREAD_COLOR), gt


# ----------------------------------------------------------------------------- mesure
_LUT = {}


def lut():
    if "t" not in _LUT:
        _LUT["t"] = ML.table({n: vsys.motif_champ(s) for n, s in vsys.SIZES.items()})
    return _LUT["t"]


def face_du_coin(J, I):
    for f, (j0, j1, i0, i1) in MCH.FACES.items():
        if j0 <= J <= j1 and i0 <= I <= i1:
            return f
    return None


def coin_feuille(sz, face, J, I):
    a, b, c, d, e, f = vsys.motif_matrice(sz, face)
    X, Y = I * 132.0, J * 132.0
    return a * X + c * Y + e, b * X + d * Y + f


def feuille_boite(sz, face, x, y):
    if face == "plateau_fixe":
        return [x, sz.D - y, 0.0]
    if face == "arriere":
        return [x, sz.D, sz.H - y]
    return [0.0, x, sz.H - y]


def _gris(timg):
    return cv2.cvtColor(timg[..., :3], cv2.COLOR_BGR2GRAY) if timg.ndim == 3 else timg


def _coins_face(sz, f, rd):
    """Coins de cases d'une face (ou du disque) : coordonnées feuille."""
    j0, j1, i0, i1 = MCH.FACES["plateau_fixe" if f == "disque" else f]
    out = []
    for J in range(j0, j1 + 1):
        for I in range(i0, i1 + 1):
            x, y = coin_feuille(sz, f, J, I)
            if f == "disque" and math.hypot(x, y) > rd - 0.5 * vsys.motif_pas(sz):
                continue
            if f == "plateau_fixe" and math.hypot(x - sz.W / 2, y - sz.D / 2) < rd:
                continue
            out.append((x, y))
    return np.array(out)


def _affine_H(gray, cand, H, tg, geo, passes=((10, 0.75), (3, 0.8))):
    """Affinage itératif par homographie : prédiction, corrélation, nouvelle homographie."""
    qi = qf = None
    for r, seuil in passes:
        u = cv2.perspectiveTransform(cand.reshape(-1, 1, 2), H).reshape(-1, 2)
        qi, qf, sc = ML.affine_coins(gray, u, cand, tg, geo, H, r=r, seuil=seuil)
        if len(qi) < 8:
            return None, None, H
        H2, inl = cv2.findHomography(qf, qi, cv2.RANSAC, 1.5)
        if H2 is None:
            return None, None, H
        inl = inl.ravel() > 0
        qi, qf, H = qi[inl], qf[inl], H2
    return qi, qf, H


FIXES = ("plateau_fixe", "arriere", "cote")
NORMALES = {"plateau_fixe": ([0, 0, 1], [0, 0, 0]), "arriere": ([0, -1, 0], [0, 1, 0]), "cote": ([1, 0, 0], [0, 0, 0])}


def motif_correspondences(gray, tex, kit, K):
    """1) lecture du motif (fenêtres 4 × 4) ; 2) par face lue : homographie et affinage des coins ;
    3) pose initiale ; 4) toutes les faces fixes, même celles où aucune fenêtre n'est entière (le sol,
    troué par le plateau), sont prédites par la pose puis affinées ; 5) le disque par sa propre homographie.
    Rend la taille lue, (obj 3D, image) des faces fixes, (plateau, image) du disque, des stats."""
    det, _ = ML.lire(gray, lut())
    taille, pts = ML.regrouper(det)
    stats = {"detections": len(det), "coins_lus": len(pts)}
    if taille is None:
        return None, None, None, stats
    sz = vsys.SIZES[taille]
    rd = kit["plateau_tournant"]["disques"]["bleu"]["r_mm"]
    groups = {}
    for (J, I), xy in pts.items():
        f = face_du_coin(J, I)
        if f is None:
            continue
        if f == "plateau_fixe":
            x, y = coin_feuille(sz, f, J, I)
            if math.hypot(x - sz.W / 2, y - sz.D / 2) < rd:
                f = "disque"
        groups.setdefault(f, []).append((J, I, xy))
    stats["lus_par_face"] = {f: len(L) for f, L in groups.items()}
    res = {}
    for f, L in groups.items():
        if len(L) < 8:
            continue
        S = np.array([coin_feuille(sz, f, J, I) for J, I, _ in L])
        Q = np.array([xy for *_, xy in L])
        H, inl = cv2.findHomography(S, Q, cv2.RANSAC, 8.0)
        if H is None or inl.sum() < 8:
            continue
        timg, geo = tex["plateau" if f == "disque" else f]
        qi, qf, H = _affine_H(gray, _coins_face(sz, f, rd), H, _gris(timg), geo)
        if qi is not None:
            res[f] = (qi, qf)
    obj = [feuille_boite(sz, f, x, y) for f in FIXES if f in res for x, y in res[f][1]]
    img = [p for f in FIXES if f in res for p in res[f][0]]
    if len(obj) < 12:
        return taille, (np.array(obj), np.array(img)), (np.zeros((0, 3)), np.zeros((0, 2))), stats
    Rc, tc, _, _ = camera_pose(np.array(obj, np.float64), np.array(img, np.float64), K)
    # prédiction par la pose et affinage de toutes les faces fixes visibles
    eye = -Rc.T @ tc
    for _ in range(2):
        obj, img = [], []
        for f in FIXES:
            nrm, p0 = NORMALES[f]
            if f != "plateau_fixe" and np.dot(nrm, eye - np.array(p0) * sz.D) <= 0:
                continue
            cand = _coins_face(sz, f, rd)
            P3 = np.array([feuille_boite(sz, f, x, y) for x, y in cand])
            u, z = project(K, Rc, tc, P3)
            ok = z > 0
            # homographie feuille -> image induite par la pose (pour le gabarit)
            Hs, _ = cv2.findHomography(cand[ok], u[ok]) if ok.sum() >= 4 else (None, None)
            if Hs is None:
                continue
            timg, geo = tex[f]
            qi, qf, sc = ML.affine_coins(gray, u[ok], cand[ok], _gris(timg), geo, Hs, r=4, seuil=0.8)
            obj += [feuille_boite(sz, f, x, y) for x, y in qf]
            img += [list(p) for p in qi]
            stats.setdefault("affines", {})[f] = len(qi)
        if len(obj) < 12:
            break
        Rc, tc, _, _ = camera_pose(np.array(obj, np.float64), np.array(img, np.float64), K)
        eye = -Rc.T @ tc
    disk = res.get("disque")
    dP = np.array([[x, -y, 0.0] for x, y in disk[1]]) if disk else np.zeros((0, 3))
    dQ = disk[0] if disk else np.zeros((0, 2))
    stats.setdefault("affines", {})["disque"] = len(dQ)
    return taille, (np.array(obj, np.float64), np.array(img, np.float64)), (dP, dQ), stats


def camera_pose(obj, imgp, K):
    ok, rvec, tvec, inl = cv2.solvePnPRansac(obj, imgp, K, None, reprojectionError=3.0,
                                             flags=cv2.SOLVEPNP_SQPNP)
    inl = inl.flatten()
    rvec, tvec = cv2.solvePnPRefineLM(obj[inl], imgp[inl], K, None, rvec, tvec)
    proj, _ = cv2.projectPoints(obj[inl], rvec, tvec, K, None)
    err = np.linalg.norm(proj.reshape(-1, 2) - imgp[inl], axis=1)
    return cv2.Rodrigues(rvec)[0], tvec.flatten(), float(np.sqrt((err ** 2).mean())), len(inl)


def backproject_plane(K, R, t, uv, z):
    """Intersection des rayons image avec le plan Z = z du repère boîte."""
    Kinv = np.linalg.inv(K)
    eye = -R.T @ t
    d = (R.T @ (Kinv @ np.c_[uv, np.ones(len(uv))].T)).T
    s = (z - eye[2]) / d[:, 2]
    return eye + d * s[:, None]


def angle_from_disk(P, Q, K, R, t, sz):
    """Méthode A : pose 6 DDL du disque (solvePnP sur les coins de cases du motif du disque, repère plateau),
    exprimée dans le repère boîte grâce à la pose caméra. θ = lacet ; le voile et le centre réel
    sortent du même calcul (contrôle mécanique)."""
    if len(P) < 6:
        return None
    # initialisation : Procrustes 2D sur le plan nominal
    Qb = backproject_plane(K, R, t, Q, sz.platter_h)[:, :2]
    Pm, Qm = P[:, :2].mean(0), Qb.mean(0)
    Hm = (P[:, :2] - Pm).T @ (Qb - Qm)
    th0 = math.atan2(Hm[0, 1] - Hm[1, 0], Hm[0, 0] + Hm[1, 1])
    Rz0 = np.array([[math.cos(th0), -math.sin(th0), 0], [math.sin(th0), math.cos(th0), 0], [0, 0, 1]])
    c0 = np.r_[Qm - Rz0[:2, :2] @ Pm, sz.platter_h]
    Rpc0 = R @ Rz0
    rvec0, _ = cv2.Rodrigues(Rpc0)
    tvec0 = R @ c0 + t
    ok, rvec, tvec = cv2.solvePnP(P, Q, K, None, rvec0, tvec0.reshape(3, 1), useExtrinsicGuess=True,
                                  flags=cv2.SOLVEPNP_ITERATIVE)
    Rpc = cv2.Rodrigues(rvec)[0]
    Rpb = R.T @ Rpc                                    # plateau -> boîte
    center = R.T @ (tvec.flatten() - t)
    th = math.atan2(Rpb[1, 0] - Rpb[0, 1], Rpb[0, 0] + Rpb[1, 1])
    tilt = math.degrees(math.acos(min(1.0, Rpb[2, 2])))
    proj, _ = cv2.projectPoints(P, rvec, tvec, K, None)
    rms = float(np.sqrt(((proj.reshape(-1, 2) - Q) ** 2).sum(1).mean()))
    Rz = np.array([[math.cos(th), -math.sin(th), 0], [math.sin(th), math.cos(th), 0], [0, 0, 1]])
    return {"theta_deg": math.degrees(th) % 360, "n_points": len(P),
            "center": center, "R_tilt": Rpb @ Rz.T, "tilt_deg": tilt,
            "center_err_mm": float(np.linalg.norm(center[:2] - [sz.W / 2, sz.D / 2])), "rms_px": rms}


def angle_from_motif(img, K, R, t, sz, kit, tex_plateau, ppm=5.0):
    """Méthode A : le motif ton sur ton du disque. L'image est redressée sur le plan du plateau grâce à la
    pose caméra (faces fixes), puis comparée au dessin du disque : angle grossier par corrélation circulaire
    (déroulé polaire), puis angle et centre fins par recalage ECC (rotation + translation)."""
    rd = kit["plateau_tournant"]["disques"]["bleu"]["r_mm"]
    n = int(2 * rd * ppm) + 1
    c0 = np.array([sz.W / 2, sz.D / 2, sz.platter_h])
    ax = (np.arange(n) - n // 2) / ppm
    X, Y = np.meshgrid(ax, -ax)                      # image redressée : x = X boîte, haut = +Y
    P = np.stack([c0[0] + X, c0[1] + Y, np.full_like(X, c0[2])], -1).reshape(-1, 3)
    uv, z = project(K, R, t, P)
    mx = uv[:, 0].reshape(n, n).astype(np.float32)
    my = uv[:, 1].reshape(n, n).astype(np.float32)
    rect = cv2.remap(img, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
    # gabarit : le disque à θ = 0, dans le même repère (p, q) = (x feuille, -y feuille)
    timg, (x0, y0, sx, sy) = tex_plateau
    tx = ((X - x0) / sx - 0.5).astype(np.float32)
    ty = ((-Y - y0) / sy - 0.5).astype(np.float32)
    tpl = cv2.remap(timg[..., :3], tx, ty, cv2.INTER_AREA if False else cv2.INTER_LINEAR)
    tpl = cv2.GaussianBlur(tpl, (0, 0), 0.7)
    g = cv2.cvtColor(rect, cv2.COLOR_BGR2GRAY).astype(np.float32)
    tg = cv2.cvtColor(tpl, cv2.COLOR_BGR2GRAY).astype(np.float32)
    r = np.hypot(X, Y)
    # masque : couronne du disque, hors objet (écart de chroma au bleu du disque)
    lab = cv2.cvtColor(rect, cv2.COLOR_BGR2LAB).astype(np.float32)[..., 1:] - 128
    ann = (r > 0.12 * rd) & (r < rd - 1.5)
    ref = np.median(lab[ann], 0)
    mask = ann & (np.linalg.norm(lab - ref, axis=2) < 22)
    if mask.sum() < 500:
        return None
    # 1) angle grossier : déroulé polaire et corrélation circulaire (pas de 0,25°)
    na = 1440
    rs = np.linspace(0.3 * rd, 0.95 * rd, 40)
    th = np.radians(np.arange(na) * 360 / na)
    PX = (rs[:, None] * np.cos(th)[None, :]) * ppm + n // 2
    PY = (-rs[:, None] * np.sin(th)[None, :]) * ppm + n // 2
    pi = cv2.remap(g, PX.astype(np.float32), PY.astype(np.float32), cv2.INTER_LINEAR)
    pt = cv2.remap(tg, PX.astype(np.float32), PY.astype(np.float32), cv2.INTER_LINEAR)
    pm = cv2.remap(mask.astype(np.float32), PX.astype(np.float32), PY.astype(np.float32), cv2.INTER_NEAREST)
    pi = (pi - pi[pm > 0].mean()) * pm
    pt = pt - pt.mean(1, keepdims=True)
    cc = np.real(np.fft.ifft(np.fft.fft(pi, axis=1) * np.conj(np.fft.fft(pt, axis=1)), axis=1)).sum(0)
    k = int(np.argmax(cc))
    th0 = k * 360 / na
    # 2) fin : ECC euclidien entre le gabarit tourné de th0 et l'image redressée
    M0 = cv2.getRotationMatrix2D((n // 2, n // 2), th0, 1.0)      # rotation trigonométrique (repère image : haut = +Y)
    tr = cv2.warpAffine(tg, M0, (n, n), flags=cv2.INTER_LINEAR)
    W = np.eye(2, 3, dtype=np.float32)
    try:
        _, W = cv2.findTransformECC(tr, g, W, cv2.MOTION_EUCLIDEAN,
                                    (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-7),
                                    mask.astype(np.uint8), 3)
    except cv2.error:
        return {"theta_deg": th0 % 360, "fine": False, "center": c0, "R_tilt": np.eye(3), "center_err_mm": 0.0}
    # W : point gabarit -> image redressée (x' = W·[x, y, 1])
    dth = math.degrees(math.atan2(W[1, 0], W[0, 0]))
    # translation du centre : image du centre du gabarit
    cx = W[0, 0] * (n // 2) + W[0, 1] * (n // 2) + W[0, 2] - n // 2
    cy = W[1, 0] * (n // 2) + W[1, 1] * (n // 2) + W[1, 2] - n // 2
    center = c0 + np.array([cx / ppm, -cy / ppm, 0.0])
    theta = (th0 - dth) % 360
    return {"theta_deg": theta, "coarse_deg": th0, "fine": True, "center": center, "R_tilt": np.eye(3),
            "center_err_mm": float(np.hypot(cx, cy) / ppm), "mask_px": int(mask.sum())}


def disk_points(gray, K, R, t, sz, kit, tex_plateau, A0, passes=2):
    """Coins de cases du motif du disque, prédits par l'angle et le centre de la méthode A grossière,
    puis affinés par corrélation avec le dessin (comme les faces fixes). Rend (P plateau, Q image)."""
    rd = kit["plateau_tournant"]["disques"]["bleu"]["r_mm"]
    cand = _coins_face(sz, "disque", rd)
    timg, geo = tex_plateau
    tg = _gris(timg)
    center, Rt_, th = A0["center"], A0.get("R_tilt", np.eye(3)), math.radians(A0["theta_deg"])
    P, Q = np.zeros((0, 3)), np.zeros((0, 2))
    for _ in range(passes):
        c, s_ = math.cos(th), math.sin(th)
        Rz = np.array([[c, -s_, 0], [s_, c, 0], [0, 0, 1]])
        Pp = np.c_[cand[:, 0], -cand[:, 1], np.zeros(len(cand))]       # repère plateau (p, q) = (x, -y)
        P3 = center + (Rt_ @ Rz @ Pp.T).T
        u, z = project(K, R, t, P3)
        Hs, _ = cv2.findHomography(cand, u)
        qi, qf, sc = ML.affine_coins(gray, u, cand, tg, geo, Hs, r=4, seuil=0.8)
        if len(qi) < 8:
            break
        P = np.c_[qf[:, 0], -qf[:, 1], np.zeros(len(qf))]
        Q = qi
        A = angle_from_disk(P, Q, K, R, t, sz)
        if A is None:
            break
        center, Rt_, th = A["center"], A["R_tilt"], math.radians(A["theta_deg"])
    return P, Q


def sample_circle(gray, K, R, t, sz, r, step_deg, min_px_per_deg, plane=None):
    """Échantillonne l'image le long d'un cercle du plateau. plane = (centre 3D, R_voile) mesurés
    (méthode A ou calibration du kit) ; par défaut plateau nominal."""
    c, Rt_ = plane if plane is not None else (np.array([sz.W / 2, sz.D / 2, sz.platter_h]), np.eye(3))
    phis = np.arange(0, 360, step_deg)

    def pts(a):
        return c + (Rt_ @ np.stack([r * np.cos(a), r * np.sin(a), np.zeros_like(a)])).T
    a = np.radians(phis)
    uv, z = project(K, R, t, pts(a))
    uv2, _ = project(K, R, t, pts(a + 0.01745))
    scale = np.linalg.norm(uv2 - uv, axis=1)            # pixels par degré, le long du cercle
    h, w = gray.shape
    ok = (z > 0) & (uv[:, 0] > 2) & (uv[:, 0] < w - 3) & (uv[:, 1] > 2) & (uv[:, 1] < h - 3) & (scale > min_px_per_deg)
    vals = cv2.remap(gray.astype(np.float32), uv[:, 0].astype(np.float32).reshape(1, -1),
                     uv[:, 1].astype(np.float32).reshape(1, -1), cv2.INTER_LINEAR).flatten()
    return phis, vals, ok


def angle_from_ring(gray, K, R, t, sz, kit, plane=None):
    """Méthode B : anneau seul. Angle grossier par le code absolu (72 secteurs de 5°),
    angle fin par la phase des graduations au degré (composante de Fourier à 360 cycles/tour)."""
    ring = kit["plateau_tournant"]["anneau"]
    b = ring["bands_mm"]
    code = np.array([int(c) for c in ring["angle_code"]])
    # 1) code : échantillons au milieu de la bande codée
    rc = (b["code_r0"] + b["code_r1"]) / 2
    phis, vals, ok = sample_circle(gray, K, R, t, sz, rc, 0.25, 0.8, plane)
    if ok.sum() < 200:
        return None
    v = vals[ok]
    thr = (np.percentile(v, 10) + np.percentile(v, 90)) / 2
    obs = (v < thr).astype(float) * 2 - 1
    best, best_th = -1e9, 0
    ph = phis[ok]
    for th in np.arange(0, 360, 0.5):
        dial = (vsys.INDEX_PHI - (ph - th)) % 360
        exp = code[(dial // vsys.CODE_SECTOR_DEG).astype(int) % len(code)] * 2 - 1
        sc = float((obs * exp).mean())
        if sc > best:
            best, best_th = sc, th
    coarse = best_th
    # 2) phase des graduations : cercle à mi-longueur des traits de 1°
    rt = b["tick_r"] - b["tick_1"] / 2
    phis, vals, ok = sample_circle(gray, K, R, t, sz, rt, 0.02, 4.0, plane)
    if ok.sum() < 500:
        return {"theta_deg": coarse % 360, "code_score": best, "fine": False}
    ph = np.radians(phis[ok])
    v = vals[ok] - vals[ok].mean()
    S = np.sum(v * np.exp(-1j * 360 * ph))
    phi0 = (-(np.angle(S) - np.pi) / 360)              # rad, position des traits sombres mod 1°
    frac = (math.degrees(phi0) - vsys.INDEX_PHI) % 1.0
    th = coarse + ((frac - coarse + 0.5) % 1.0 - 0.5)
    return {"theta_deg": th % 360, "coarse_deg": coarse, "code_score": best, "fine": True,
            "arc_deg": float(ok.sum() * 0.02)}


def read_serial(gray, K, R, t, kit):
    """Lit une des bandes de numéro de série (plateau fixe, mur arrière) à partir de la pose caméra."""
    h, w = gray.shape
    for face in ("plateau_fixe", "arriere"):
        ser = kit["boards"][face].get("serial")
        if not ser:
            continue
        uv, z = project(K, R, t, np.array(ser["cells_box_mm"]))
        if (z <= 0).any() or (uv < 1).any() or (uv[:, 0] > w - 2).any() or (uv[:, 1] > h - 2).any():
            continue
        v = cv2.remap(gray.astype(np.float32), uv[:, 0].astype(np.float32).reshape(1, -1),
                      uv[:, 1].astype(np.float32).reshape(1, -1), cv2.INTER_LINEAR).flatten()
        thr = (v.min() + v.max()) / 2
        s = vsys.decode_serial("".join("1" if x < thr else "0" for x in v))
        if s is not None:
            return s
    return None


def segment(img, K, R, t, sz, kit, theta, gt):
    """Segmentation de l'objet sur le disque de pose par distance chromatique (a*, b*)."""
    h, w = gt.shape
    pl = kit["plateau_tournant"]
    disk = list(pl["disques"].values())[0]
    rd = disk["r_mm"]
    a = np.linspace(0, 2 * np.pi, 360)
    poly = np.stack([sz.W / 2 + rd * np.cos(a), sz.D / 2 + rd * np.sin(a), np.full_like(a, sz.platter_h)], 1)
    uv, _ = project(K, R, t, poly)
    region = np.zeros((h, w), np.uint8)
    cv2.fillPoly(region, [uv.astype(np.int32)], 255)
    # bordure de 3 px retirée
    region = cv2.erode(region, np.ones((7, 7), np.uint8)) > 0
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32)
    ab = lab[..., 1:] - 128
    ref = np.median(ab[region & (np.hypot(ab[..., 0], ab[..., 1]) > 25)], axis=0)
    dist = np.linalg.norm(ab - ref, axis=2)
    fg = (dist > 22).astype(np.uint8)
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)) > 0
    pred, truth = fg & region, gt & region
    inter, union = (pred & truth).sum(), (pred | truth).sum()
    return (float(inter / union) if union else 1.0), pred


# ----------------------------------------------------------------------------- boucle
OBJECTS = {"alu": (128, 128, 128), "blanc": (235, 235, 235), "noir": (30, 30, 30), "bleu": (170, 80, 40)}


def run(sizes, n, res, save, realistic=False):
    OUT.mkdir(exist_ok=True)
    results = {}
    rng = np.random.default_rng(42)
    for name in sizes:
        sz = vsys.SIZES[name]
        rows = []
        Wi, Hi = res, res * 3 // 4
        fx = Wi / 2 / math.tan(math.radians(33))     # téléphone : ~66° de champ horizontal
        K = np.array([[fx, 0, Wi / 2], [0, fx, Hi / 2], [0, 0, 1]])
        texs = {}
        K0 = K
        for k in range(n):
            K = K0
            el = [12, 30, 50, 70][k % 4]
            az = float(rng.uniform(-35, 35))
            theta = float(rng.uniform(0, 360))
            objn = list(OBJECTS)[k % len(OBJECTS)]
            disk = "vert" if objn == "bleu" else "bleu"
            if disk not in texs:
                texs[disk] = textures(sz, disk)
            tex, kit = texs[disk]
            dist = 1.45 * sz.W
            target = np.array([sz.W / 2, sz.D / 2, 0.12 * sz.H])
            eye = target + dist * np.array([math.cos(math.radians(el)) * math.sin(math.radians(az)),
                                            -math.cos(math.radians(el)) * math.cos(math.radians(az)),
                                            math.sin(math.radians(el))])
            R, t = look_at(eye, target)
            obj = (0.22 * sz.R, 0.5 * sz.R, OBJECTS[objn])
            pert, K_est = None, K
            if realistic:
                # défauts réalistes : excentricité 0,3 mm, voile du plateau 0,2°, calibration caméra
                # imparfaite (focale ±0,5 %, centre optique ±3 px)
                a0 = rng.uniform(0, 2 * np.pi)
                pert = (0.3 * math.cos(a0), 0.3 * math.sin(a0), *rng.normal(0, 0.15, 2))
                K_est = K.copy()
                K_est[0, 0] *= 1 + rng.normal(0, 0.005)
                K_est[1, 1] = K_est[0, 0]
                K_est[:2, 2] += rng.normal(0, 3, 2)
            img, gt = render(sz, tex, K, R, t, (Wi, Hi), math.radians(theta), obj, rng=rng, pert=pert)
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            row = {"el": el, "az": round(az, 1), "theta": round(theta, 3), "objet": objn, "disque": disk}
            taille, fixed, dsk, st = motif_correspondences(gray, tex, kit, K_est)
            row["motif"] = st
            row["size_detected"] = taille
            if taille is None or len(fixed[0]) < 12:
                row["fail"] = "motif non lu"
                rows.append(row)
                print(name, row)
                continue
            obj3, img2 = fixed
            row["points"] = int(len(obj3))
            K = K_est
            Rc, tc, rms, ninl = camera_pose(obj3, img2, K)
            row["reproj_rms_px"] = round(rms, 3)
            row["cam_pos_err_mm"] = round(float(np.linalg.norm(-Rc.T @ tc - eye)), 2)
            row["serial_ok"] = read_serial(gray, K, Rc, tc, kit) == TEST_SERIAL
            A = angle_from_motif(img, K, Rc, tc, sz, kit, tex["plateau"])
            if A:
                # pose 6 DDL du disque (voile compris) sur les coins de cases du disque, affinés
                dP, dQ = disk_points(gray, K, Rc, tc, sz, kit, tex["plateau"], A)
                A6 = angle_from_disk(dP, dQ, K, Rc, tc, sz) if len(dP) >= 8 else None
                if A6:
                    A = A6
                    row["A_points"] = A6["n_points"]
                    row["A_tilt_deg"] = round(A6["tilt_deg"], 3)
                row["A_err_deg"] = round(((A["theta_deg"] - theta + 180) % 360) - 180, 4)
                row["A_center_err_mm"] = round(A["center_err_mm"], 3)
            # méthode B : anneau seul ; le centre et le voile viennent de la calibration du plateau
            # (ici la méthode A de la même vue, en pratique une mesure enregistrée par plateau)
            B = angle_from_ring(gray, K, Rc, tc, sz, kit, (A["center"], A["R_tilt"]) if A else None)
            if B:
                row["B_err_deg"] = round(float(((B["theta_deg"] - theta + 180) % 360) - 180), 4)
                row["B_code_score"] = round(B["code_score"], 3)
            iou, pred = segment(img, K, Rc, tc, sz, kit, A["theta_deg"] if A else theta, gt)
            row["seg_iou"] = round(iou, 4)
            rows.append(row)
            if save and k < 4 and not realistic:
                vis = img.copy()
                for p_ in img2:
                    cv2.circle(vis, (int(p_[0]), int(p_[1])), 3, (0, 200, 0), -1)
                for p_ in dsk[1]:
                    cv2.circle(vis, (int(p_[0]), int(p_[1])), 3, (0, 140, 255), -1)
                cnts, _ = cv2.findContours(pred.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                cv2.drawContours(vis, cnts, -1, (0, 255, 255), 3)
                cv2.putText(vis, f"kit {row.get('size_detected')}  theta vrai {theta:.2f}  A {A['theta_deg'] if A else float('nan'):.2f}"
                                 f"  B {B['theta_deg'] if B else float('nan'):.2f}  IoU {iou:.3f}",
                            (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 255), 3)
                cv2.imwrite(str(OUT / f"rendu_{name}_{k}_el{el}.jpg"), vis, [cv2.IMWRITE_JPEG_QUALITY, 85])
                cv2.imwrite(str(OUT / f"brut_{name}_{k}_el{el}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 85])
            print(name, row)
        results[name] = rows
    summary = {}
    for name, rows in results.items():
        ok = [r for r in rows if "A_err_deg" in r]
        if not ok:
            summary[name] = {"vues": len(rows), "echecs": len(rows)}
            continue
        aerr = np.abs([r["A_err_deg"] for r in ok])
        berr = np.abs([r["B_err_deg"] for r in rows if "B_err_deg" in r])
        summary[name] = {
            "vues": len(rows), "A_vues": len(ok),
            "points_moy": round(float(np.mean([r.get("points", 0) for r in rows])), 1),
            "taille_identifiee": sum(r.get("size_detected") == name for r in rows),
            "serie_lue": sum(bool(r.get("serial_ok")) for r in rows),
            "A_moy_deg": round(float(aerr.mean()), 4), "A_max_deg": round(float(aerr.max()), 4),
            "B_moy_deg": round(float(berr.mean()), 4) if len(berr) else None,
            "B_max_deg": round(float(berr.max()), 4) if len(berr) else None,
            "B_vues": int(len(berr)),
            "reproj_rms_px_moy": round(float(np.mean([r["reproj_rms_px"] for r in ok])), 3),
            "seg_iou_moy": round(float(np.mean([r["seg_iou"] for r in ok])), 4),
            "seg_iou_min": round(float(np.min([r["seg_iou"] for r in ok])), 4),
        }
    tag = "realiste" if realistic else "ideal"
    (OUT / f"results_{tag}.json").write_text(json.dumps({"resolution": [res, res * 3 // 4], "mode": tag,
                                                  "summary": summary,
                                                  "views": results}, ensure_ascii=False, indent=1))
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", nargs="+", default=list(vsys.SIZES))
    ap.add_argument("--n", type=int, default=12)
    ap.add_argument("--res", type=int, default=2000)
    ap.add_argument("--no-save", action="store_true")
    ap.add_argument("--realiste", action="store_true", help="excentricité, voile, calibration imparfaite")
    a = ap.parse_args()
    run(a.sizes, a.n, a.res, not a.no_save, a.realiste)
