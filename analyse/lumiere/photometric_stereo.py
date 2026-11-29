"""Analyse de l'éclairage : stéréo photométrique en champ proche et mesure de hauteur par les ombres.

Toutes les positions sont en mm, dans le repère boîte (voir hardware/lumiere/params_lumiere.py).

Chaîne pour une vue (caméra immobile, objet immobile) :
  1. images linéaires : RAW/DNG de préférence ; sinon JPEG linéarisé (srgb_vers_lineaire) ;
  2. soustraction de l'image « noir » (tous spots éteints) pour retirer la lumière ambiante ;
  3. points 3D initiaux de chaque pixel (plan du plateau ou maillage grossier de la photogrammétrie) ;
  4. stereo_photometrique_champ_proche : directions et atténuations par pixel, normales, albédo,
     puis intégration en hauteur, et on recommence 2 à 3 fois avec les nouveaux points ;
  5. la hauteur PS donne le relief fin ; la basse fréquence vient de la photogrammétrie.

Les ombres portées par les spots rasants donnent des hauteurs absolues (hauteur_par_ombre).
"""
import numpy as np


# ---------- images ----------
def srgb_vers_lineaire(img):
    """Inverse de la courbe sRGB, img en [0, 1]. À défaut de RAW, à valider avec une charte de gris."""
    img = np.asarray(img, dtype=np.float64)
    return np.where(img <= 0.04045, img / 12.92, ((img + 0.055) / 1.055) ** 2.4)


def soustraire_noir(images, noir):
    """Retire l'image prise spots éteints (lumière ambiante + biais du capteur)."""
    return np.clip(np.asarray(images, dtype=np.float64) - np.asarray(noir, dtype=np.float64)[None], 0, None)


# ---------- modèle de source ----------
def eclairement_sources(points, positions, axes, n_profil, flux):
    """Directions unitaires (K,...,3) et facteur d'éclairement (K,...) de chaque source en chaque point.

    Modèle de source ponctuelle proche : E = flux * cos(angle à l'axe)^n / d².
    points (...,3) ; positions, axes (K,3) ; n_profil, flux (K,).
    """
    P = np.asarray(points, dtype=np.float64)
    out_l, out_e = [], []
    for k in range(len(positions)):
        v = np.asarray(positions[k], dtype=np.float64) - P
        d2 = np.sum(v * v, axis=-1)
        l = v / np.sqrt(d2)[..., None]
        cos_axe = np.clip(-np.sum(l * np.asarray(axes[k]), axis=-1), 0, None)
        out_l.append(l)
        out_e.append(flux[k] * cos_axe ** n_profil[k] / d2)
    return np.stack(out_l), np.stack(out_e)


# ---------- résolution ----------
def stereo_photometrique(I, Ldir, E=None, seuil_ombre=0.05, seuil_sature=0.98, n_rejet_haut=0):
    """Normales et albédo par moindres carrés pondérés, pixel par pixel.

    I (K,H,W) intensités linéaires sans ambiant ; Ldir (K,H,W,3) ou (K,3) directions unitaires ;
    E (K,H,W) facteurs d'éclairement (None = 1). On écarte les mesures dans l'ombre (I < seuil_ombre * max du pixel),
    saturées, et optionnellement les n_rejet_haut plus fortes (reflets spéculaires).
    Retourne normales (H,W,3), albédo (H,W), nombre de mesures retenues (H,W).
    """
    I = np.asarray(I, dtype=np.float64)
    K, H, W = I.shape
    Ldir = np.asarray(Ldir, dtype=np.float64)
    if Ldir.ndim == 2:
        Ldir = np.broadcast_to(Ldir[:, None, None, :], (K, H, W, 3))
    E = np.ones_like(I) if E is None else np.asarray(E, dtype=np.float64)
    J = I / np.maximum(E, 1e-12)                       # ramène chaque mesure à un éclairement unité
    w = np.ones_like(I)
    imax = I.max(axis=0, keepdims=True)
    w[I < seuil_ombre * imax] = 0
    w[I >= seuil_sature] = 0
    if n_rejet_haut > 0:
        ordre = np.argsort(-J, axis=0)
        for r in range(n_rejet_haut):
            np.put_along_axis(w, ordre[r:r + 1], 0, axis=0)
    A = np.einsum("khw,khwi,khwj->hwij", w, Ldir, Ldir)
    b = np.einsum("khw,khw,khwi->hwi", w, J, Ldir)
    A = A + np.eye(3) * 1e-9
    g = np.linalg.solve(A, b[..., None])[..., 0]
    rho = np.linalg.norm(g, axis=-1)
    n = g / np.maximum(rho, 1e-12)[..., None]
    nb = w.sum(axis=0)
    n[nb < 3] = np.nan
    rho[nb < 3] = np.nan
    return n, rho, nb


def integrer_normales(n, pas_mm):
    """Hauteur (mm) à partir des normales (H,W,3), méthode de Frankot-Chellappa (FFT). Moyenne nulle.

    Convention : image en x vers la droite (colonnes), y vers le bas (lignes) ; z vers la caméra.
    """
    nz = np.where(np.abs(n[..., 2]) < 1e-3, 1e-3, n[..., 2])
    p = -n[..., 0] / nz                                # dz/dx
    q = -n[..., 1] / nz                                # dz/dy
    p = np.nan_to_num(p)
    q = np.nan_to_num(q)
    H, W = p.shape
    # symétrisation pour éviter les effets de bord de la FFT
    P = np.block([[p, -p[:, ::-1]], [p[::-1, :], -p[::-1, ::-1]]])
    Q = np.block([[q, q[:, ::-1]], [-q[::-1, :], -q[::-1, ::-1]]])
    u = np.fft.fftfreq(2 * W) * 2 * np.pi
    v = np.fft.fftfreq(2 * H) * 2 * np.pi
    U, V = np.meshgrid(u, v)
    denom = U ** 2 + V ** 2
    denom[0, 0] = 1
    Z = (-1j * U * np.fft.fft2(P) - 1j * V * np.fft.fft2(Q)) / denom
    Z[0, 0] = 0
    z = np.real(np.fft.ifft2(Z))[:H, :W] * pas_mm
    return z - z.mean()


def stereo_photometrique_champ_proche(I, points0, sources, iterations=3, pas_mm=None, axe_vue=(0, 0, 1), **kw):
    """Stéréo photométrique avec sources proches : les directions et les 1/d² dépendent du point.

    I (K,H,W) ; points0 (H,W,3) points 3D initiaux (mm, repère boîte) ; sources = dict avec 'position' (K,3),
    'axe' (K,3), 'n' (K,), 'flux' (K,). Vue de dessus orthographique dans cette version de référence : les lignes
    de l'image suivent -Y boîte, les colonnes +X boîte (cas du bras à 90°). pas_mm = taille d'un pixel sur l'objet.
    """
    pts = np.array(points0, dtype=np.float64)
    z_base = pts[..., 2].mean()
    for _ in range(iterations):
        Ldir, E = eclairement_sources(pts, sources["position"], sources["axe"], sources["n"], sources["flux"])
        n, rho, nb = stereo_photometrique(I, Ldir, E, **kw)
        # passage repère boîte -> repère image (x colonnes = +X, y lignes = -Y, z = +Z)
        n_img = np.stack([n[..., 0], -n[..., 1], n[..., 2]], axis=-1)
        z = integrer_normales(n_img, pas_mm)
        pts[..., 2] = z_base + z
    return n, rho, pts[..., 2], nb


# ---------- ombres ----------
def point_le_plus_proche(p1, d1, p2, d2):
    """Milieu du plus court segment entre deux droites (point, direction) et longueur de ce segment."""
    p1, d1, p2, d2 = (np.asarray(a, dtype=np.float64) for a in (p1, d1, p2, d2))
    d1 = d1 / np.linalg.norm(d1)
    d2 = d2 / np.linalg.norm(d2)
    w0 = p1 - p2
    a, b, c = d1 @ d1, d1 @ d2, d2 @ d2
    d, e = d1 @ w0, d2 @ w0
    den = a * c - b * b
    if abs(den) < 1e-12:
        raise ValueError("droites parallèles")
    s = (b * e - c * d) / den
    t = (a * e - b * d) / den
    q1, q2 = p1 + s * d1, p2 + t * d2
    return (q1 + q2) / 2, float(np.linalg.norm(q1 - q2))


def hauteur_par_ombre(source, ombre_sol, camera, rayon_bord):
    """Point 3D d'une arête qui projette une ombre.

    source : position du spot ; ombre_sol : point du bord de l'ombre sur un plan connu (plateau, mire) ;
    camera : centre optique ; rayon_bord : direction du rayon caméra vers l'arête dans l'image.
    L'arête est sur la droite source -> ombre et sur le rayon caméra : on les intersecte.
    Retourne (point 3D, écart entre les deux droites en mm = indicateur de qualité).
    """
    source = np.asarray(source, dtype=np.float64)
    return point_le_plus_proche(source, np.asarray(ombre_sol) - source, camera, rayon_bord)


def hauteur_marche(longueur_ombre_mm, elevation_source_deg):
    """Hauteur d'une marche à partir de la longueur de son ombre sur une surface plane : h = l * tan(élévation)."""
    return longueur_ombre_mm * np.tan(np.radians(elevation_source_deg))


def deformation(hauteur, masque_reference=None):
    """Écart à un plan ajusté (mm) : planéité, enfoncements, bosses. Le plan est ajusté sur masque_reference."""
    H, W = hauteur.shape
    yy, xx = np.mgrid[0:H, 0:W]
    m = np.isfinite(hauteur) if masque_reference is None else (masque_reference & np.isfinite(hauteur))
    A = np.c_[xx[m], yy[m], np.ones(m.sum())]
    c, *_ = np.linalg.lstsq(A, hauteur[m], rcond=None)
    plan = c[0] * xx + c[1] * yy + c[2]
    ecart = hauteur - plan
    return ecart, {"planeite_mm": float(np.nanmax(ecart[m]) - np.nanmin(ecart[m])), "plan": c.tolist()}
