"""Tests synthétiques : python -m pytest analyse/lumiere -q

On rend une plaque avec une bosse et une rainure, éclairée par les 6 spots hauts de la taille M
(positions nominales de hardware/lumiere/sources/sources_M.json), puis on retrouve normales et relief.
"""
import json
import os

import numpy as np

import photometric_stereo as PS

ICI = os.path.dirname(os.path.abspath(__file__))
SOURCES = os.path.join(ICI, "..", "..", "hardware", "lumiere", "sources", "sources_M.json")
CENTRE = np.array([148.5, 105.0, 8.0])   # centre du plateau tournant en repère boîte (dessus à 8 mm du fond)


def sources_hautes(variation_flux=True):
    data = json.load(open(SOURCES, encoding="utf-8"))
    s = [x for x in data["sources"] if x["type"] == "spot" and x["rangee"] == "haute"]
    k = len(s)
    rng = np.random.default_rng(1)
    flux = 4e4 * (1 + (0.2 * rng.uniform(-1, 1, k) if variation_flux else 0))
    return {
        "id": [x["id"] for x in s],
        "position": np.array([x["position_mm"] for x in s]),
        "axe": np.array([x["axe"] for x in s]),
        "n": np.ones(k),
        "flux": flux,
    }


def scene(pas=0.1, demi=15.0):
    """Plaque à z = 8 mm, bosse sphérique (Ø 12, h 1 mm) et rainure en V (0,3 mm) ; vue de dessus."""
    xs = CENTRE[0] + np.arange(-demi, demi, pas)
    ys = CENTRE[1] + demi - np.arange(0, 2 * demi, pas)        # lignes : Y décroissant
    X, Y = np.meshgrid(xs, ys)
    dx, dy = X - CENTRE[0] + 5, Y - CENTRE[1]
    R, h = (6.0 ** 2 + 1.0 ** 2) / (2 * 1.0), 1.0               # rayon de la calotte
    r2 = dx ** 2 + dy ** 2
    bosse = np.where(r2 < 36, np.sqrt(np.maximum(R ** 2 - r2, 0)) - (R - h), 0)
    u = X - CENTRE[0] - 7
    rainure = -np.clip(0.3 - np.abs(u) * 0.3, 0, None)          # V de 2 mm de large
    Z = CENTRE[2] + bosse + rainure
    gy, gx = np.gradient(Z, -pas, pas)                         # dZ/dY (lignes vers -Y), dZ/dX
    n = np.stack([-gx, -gy, np.ones_like(Z)], axis=-1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    albedo = 0.6 + 0.2 * (np.sin(X) > 0)
    return np.stack([X, Y, Z], axis=-1), n, albedo, bosse


def rendu(points, n, albedo, src, bruit=0.002, seed=0):
    Ldir, E = PS.eclairement_sources(points, src["position"], src["axe"], src["n"], src["flux"])
    I = albedo[None] * E * np.clip(np.sum(Ldir * n[None], axis=-1), 0, None)
    I = I / I.max() * 0.9
    rng = np.random.default_rng(seed)
    return np.clip(I + rng.normal(0, bruit, I.shape), 0, 1)


def erreur_angulaire(a, b):
    c = np.clip(np.sum(a * b, axis=-1), -1, 1)
    return np.degrees(np.arccos(c))


def test_champ_proche_meilleur_que_lointain():
    src = sources_hautes()
    pts, n_vrai, albedo, _ = scene()
    I = rendu(pts, n_vrai, albedo, src)
    plan = pts.copy()
    plan[..., 2] = CENTRE[2]                               # on ne connaît que le plan du plateau
    # hypothèse « sources lointaines » : une direction par source, prise au centre, sans 1/d²
    Lc, Ec = PS.eclairement_sources(CENTRE[None, None], src["position"], src["axe"], src["n"], src["flux"])
    n_loin, _, _ = PS.stereo_photometrique(I, Lc[:, 0, 0], np.broadcast_to(Ec[:, 0, 0][:, None, None], I.shape))
    n_proche, _, _, _ = PS.stereo_photometrique_champ_proche(I, plan, src, iterations=3, pas_mm=0.1)
    e_loin = np.nanmedian(erreur_angulaire(n_loin, n_vrai))
    e_proche = np.nanmedian(erreur_angulaire(n_proche, n_vrai))
    print("erreur médiane : lointain %.2f°, champ proche %.2f°" % (e_loin, e_proche))
    assert e_proche < 0.5
    assert e_proche < e_loin / 3


def test_relief_bosse():
    src = sources_hautes()
    pts, n_vrai, albedo, bosse = scene()
    I = rendu(pts, n_vrai, albedo, src)
    plan = pts.copy()
    plan[..., 2] = CENTRE[2]
    _, _, z, _ = PS.stereo_photometrique_champ_proche(I, plan, src, iterations=3, pas_mm=0.1)
    ecart, info = PS.deformation(z, masque_reference=(bosse == 0) & (np.abs(pts[..., 0] - CENTRE[0] - 7) > 1.5))
    h = np.nanmax(ecart)
    print("hauteur de la bosse retrouvée : %.3f mm (vraie 1,000)" % h)
    assert abs(h - 1.0) < 0.08


def test_albedo_independant_du_flux():
    src = sources_hautes()
    pts, n_vrai, albedo, _ = scene()
    I = rendu(pts, n_vrai, albedo, src, bruit=0)
    _, rho, _, _ = PS.stereo_photometrique_champ_proche(I, pts, src, iterations=1, pas_mm=0.1)
    ratio = rho[albedo > 0.7].mean() / rho[albedo < 0.7].mean()
    assert abs(ratio - 0.8 / 0.6) < 0.01


def test_hauteur_par_ombre():
    # arête à 12 mm au-dessus du plateau, éclairée par le spot rasant R3, caméra au-dessus (bras à 90°)
    data = json.load(open(SOURCES, encoding="utf-8"))
    r3 = np.array([x["position_mm"] for x in data["sources"] if x["id"] == "R3"][0], dtype=float)
    src = r3 + np.array([0, 0, 25.0])                     # R3 relevé de 25 mm pour un cas lisible
    arete = CENTRE + np.array([10.0, -5.0, 12.0])
    d = arete - src
    ombre = src + d * ((CENTRE[2] - src[2]) / d[2])       # intersection avec le plan du plateau
    cam = CENTRE + np.array([0, 0, 360.0])
    p, ecart = PS.hauteur_par_ombre(src, ombre, cam, arete - cam)
    assert np.allclose(p, arete, atol=1e-6) and ecart < 1e-6
    # erreur de 1 pixel (0,1 mm) sur le bord de l'ombre
    p2, _ = PS.hauteur_par_ombre(src, ombre + np.array([0.1, 0, 0]), cam, arete - cam)
    assert abs(p2[2] - arete[2]) < 0.1


def test_hauteur_marche():
    assert abs(PS.hauteur_marche(10.0, 45.0) - 10.0) < 1e-9
