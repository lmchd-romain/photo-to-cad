"""Géométrie du motif zd-2 (« pièces de A + ombre ») reprise du dépôt tangify
(marque/exploration/zd-motif-ombre/scripts/zd.py, y-s-affinage/scripts/motif.py, zb-s-ombre/scripts/geo.py) :
mêmes cotes, même ombre, même filet. Rien n'y est validé côté marque : si Tangify change le motif, on reprend ici.

Unités du motif : une case = PAS = 132 unités. Trait 48 (vertical) / 44 (horizontal), congé 32,5, pan 46 (pied)
ou 58 (croix), bouts 6. Lumière d'en haut à gauche : ombre = balayage de la pièce le long de (26, 26) ;
face = pièce moins un filet de 9 ; encre = ombre − face. Avec une face de la couleur du fond, seule l'encre
s'imprime (filet + ombre).
"""
import math
from functools import lru_cache

import numpy as np
from shapely import affinity
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from . import champ as CH

PAS = 132.0
V, H = 48.0, 44.0
R = 32.526911934581186
RE = 6.0
PAN_PIED, PAN_CROIX = 46.0, 58.0
EPS = 0.6
L_OMBRE, FILET = 26.0, 9.0


def _sommet(p0, p1, p2, r):
    ux, uy = p0[0] - p1[0], p0[1] - p1[1]
    vx, vy = p2[0] - p1[0], p2[1] - p1[1]
    lu, lv = math.hypot(ux, uy), math.hypot(vx, vy)
    ux, uy, vx, vy = ux / lu, uy / lu, vx / lv, vy / lv
    ang = math.acos(max(-1.0, min(1.0, ux * vx + uy * vy)))
    if r < 1e-9 or abs(math.pi - ang) < 1e-6:
        return None
    t = r / math.tan(ang / 2)
    a = (p1[0] + ux * t, p1[1] + uy * t)
    b = (p1[0] + vx * t, p1[1] + vy * t)
    bx, by = ux + vx, uy + vy
    lb = math.hypot(bx, by)
    h = r / math.sin(ang / 2)
    return a, b, (p1[0] + bx / lb * h, p1[1] + by / lb * h)


def _arrondi(pts, pas=1.0):
    """Polygone à sommets arrondis (arcs tangents), échantillonné."""
    out, m = [], len(pts)
    for i in range(m):
        x, y, r = pts[i]
        s = _sommet(pts[i - 1][:2], (x, y), pts[(i + 1) % m][:2], r)
        if s is None:
            out.append((x, y))
            continue
        a, b, (cx, cy) = s
        a0, a1 = math.atan2(a[1] - cy, a[0] - cx), math.atan2(b[1] - cy, b[0] - cx)
        d = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        q = max(6, int(abs(d) * r / pas))
        out.extend((cx + r * math.cos(a0 + d * t / q), cy + r * math.sin(a0 + d * t / q)) for t in range(q + 1))
    return Polygon(out).buffer(0)


def _pied():
    c = PAS / 2
    v, h = V / 2, H / 2
    a, b = -EPS, PAS + EPS
    return [(c - v, a, 0), (c + v, a, 0), (c + v, c - h, R), (b, c - h, 0), (b, c + h, 0),
            (c - v + PAN_PIED, c + h, RE), (c - v, c + h - PAN_PIED, RE)]


def _croix():
    """La croix de A : deux pièces pliées dos à dos, joint « \\ » (parallèle à la lumière)."""
    c = PAS / 2
    v, h = V / 2, H / 2
    a, b = -EPS, PAS + EPS
    ne = [(c - v, a, 0), (c + v, a, 0), (c + v, c - h, R), (b, c - h, 0), (b, c + h, 0),
          (c - v + PAN_CROIX, c + h, 6), (c - v, c + h - PAN_CROIX, 6)]
    so = [(c + v, b, 0), (c - v, b, 0), (c - v, c + h, R), (a, c + h, 0), (a, c - h, 0),
          (c + v - PAN_CROIX, c - h, 6), (c + v, c - h + PAN_CROIX, 6)]
    return [_arrondi(ne), _arrondi(so)]


@lru_cache(maxsize=None)
def tuile(cd):
    """Pièces d'une case de code cd (N=1, E=2, S=4, O=8), repère SVG de la case (y vers le bas)."""
    B = {n for n, bit in zip("NESO", (1, 2, 4, 8)) if cd & bit}
    if not B:
        return []
    if len(B) == 4:
        return _croix()
    c, a, b = PAS / 2, -EPS, PAS + EPS
    if B == {"N", "S"}:          # le fût droit (interdit par la règle, dessiné pour les cases de bord)
        return [box(c - V / 2, a, c + V / 2, b)]
    if B == {"E", "O"}:
        return [box(a, c - H / 2, b, c + H / 2)]
    if len(B) != 2:
        raise ValueError(f"case impossible : {sorted(B)}")
    p = _pied()
    mx, my = "O" in B, "S" in B
    if mx:
        p = [(PAS - x, y, r) for x, y, r in p]
    if my:
        p = [(x, PAS - y, r) for x, y, r in p]
    if mx != my:
        p = p[::-1]
    return [_arrondi(p)]


def balayage(P, v):
    parts = [P, affinity.translate(P, v[0], v[1])]
    for g in getattr(P, "geoms", [P]):
        for ring in [g.exterior] + list(g.interiors):
            c = list(ring.coords)
            for a, b in zip(c, c[1:]):
                q = Polygon([a, b, (b[0] + v[0], b[1] + v[1]), (a[0] + v[0], a[1] + v[1])])
                if q.area > 1e-9:
                    parts.append(q.buffer(0))
    return unary_union(parts).buffer(0)


def encre(c, cases, marge=1):
    """Encre (filet + ombre) des cases listées [(j, i)] du champ c, en unités du motif (coin (0, 0) du champ
    à l'origine). Les cases voisines (marge) sont prises pour que les pièces et leurs ombres se raccordent."""
    cd = CH.code4(CH.bras(c))
    m, n = cd.shape
    sel = set()
    for j, i in cases:
        for dj in range(-marge, marge + 1):
            for di in range(-marge, marge + 1):
                if 0 <= j + dj < m and 0 <= i + di < n:
                    sel.add((j + dj, i + di))
    P = []
    for j, i in sel:
        for p in tuile(int(cd[j, i])):
            P.append(affinity.translate(p, i * PAS, j * PAS))
    U = unary_union(P).buffer(0)
    sw = balayage(U, (L_OMBRE, L_OMBRE))
    fa = U.buffer(-FILET, join_style="round", quad_segs=16)
    return sw.difference(fa).buffer(0)


def d_de(g, nd=2):
    out = []
    f = lambda v: f"{round(v, nd):g}"
    g = g.simplify(0.05, preserve_topology=True)
    for p in getattr(g, "geoms", [g]):
        if p.is_empty or p.geom_type != "Polygon":
            continue
        for ring in [p.exterior] + list(p.interiors):
            cs = list(ring.coords)[:-1]
            out.append("M" + "L".join(f"{f(x)} {f(y)}" for x, y in cs) + "Z")
    return "".join(out)


def encre_face(c, face):
    j0, j1, i0, i1 = CH.FACES[face]
    g = encre(c, [(j, i) for j in range(j0, j1) for i in range(i0, i1)])
    return g.intersection(box(i0 * PAS, j0 * PAS, i1 * PAS, j1 * PAS)).buffer(0)
