"""Lecteur du motif Tangify codé : image -> correspondances (point image, point feuille) par face.

Côté moteur seulement (il a besoin des champs secrets). Étapes :
  1. carte d'encre : 1 - gris / fond local (le fond est pris par un maximum glissant), pour le noir sur blanc
     comme pour le ton sur ton du disque ;
  2. réseau local : sur des imagettes qui se recouvrent, la transformée de Fourier donne les deux vecteurs
     de la grille des cases (pas et direction, perspective comprise localement) ;
  3. calage : parmi 8 × 8 décalages, celui qui laisse les coins des cases vides et les milieux des côtés
     contrastés (les bras traversent les côtés en leur milieu, jamais les coins) ;
  4. lecture : chaque milieu de côté est un bras ou non ; chaque case doit avoir 0, 2 ou 4 bras (contrôle
     de parité) ; chaque fenêtre 4 × 4 lue est cherchée dans la table (rotations comprises) ;
  5. vote : dans une imagette, toutes les fenêtres doivent dire la même chose (même translation, même
     rotation) ; on garde les coins des fenêtres d'accord, avec leur position absolue ;
  6. par face : homographie robuste (RANSAC), puis chaque coin de case visible est affiné au dixième de
     pixel par corrélation avec le dessin attendu (le motif est connu au trait près).
"""
import math
from collections import Counter, defaultdict

import cv2
import numpy as np

from . import champ as CH

K = CH.K


# ----------------------------------------------------------------------------- table des fenêtres
def table(champs):
    """{clé: (taille, face, j, i, q)} : fenêtre (j, i) (case haut-gauche) d'origine, vue tournée de q quarts
    de tour horaires."""
    from numpy.lib.stride_tricks import sliding_window_view as sw
    lut = {}
    for t, c in champs.items():
        cd = CH.code4(CH.bras(c))
        for f, (j0, j1, i0, i1) in CH.FACES.items():
            W = sw(cd[j0:j1, i0:i1], (K, K))
            for q in range(4):
                ks = CH.cles_vec(W)
                for a in range(ks.shape[0]):
                    for b in range(ks.shape[1]):
                        lut[int(ks[a, b])] = (t, f, j0 + a, i0 + b, q)
                W = CH._rot_vec(W)
    return lut


def _coins_tournes(q):
    """obs[a, b] = (jj, ii) du coin d'origine pour une fenêtre vue tournée de q quarts de tour horaires."""
    jj, ii = np.mgrid[0:K + 1, 0:K + 1]
    return np.rot90(jj, -q), np.rot90(ii, -q)


# ----------------------------------------------------------------------------- 1. encre
def carte_encre(gray, k_fond=41):
    g = gray.astype(np.float32) + 1.0
    fond = cv2.dilate(g, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_fond, k_fond)))
    fond = cv2.GaussianBlur(fond, (0, 0), k_fond / 4)
    return np.clip(1.0 - g / np.maximum(fond, 1.0), 0, 1)


# ----------------------------------------------------------------------------- 2. réseau local
_HANN = {}


def _hann(S):
    if S not in _HANN:
        h = np.hanning(S).astype(np.float32)
        _HANN[S] = np.outer(h, h)
    return _HANN[S]


def _pics(M, fr, n=10, rmin=4):
    """Maxima locaux (demi-plan) du module de la FFT centrée."""
    Mm = M.copy()
    out = []
    for _ in range(n):
        y, x = np.unravel_index(np.argmax(Mm), Mm.shape)
        v = Mm[y, x]
        if v <= 0:
            break
        out.append((fr[1][y, x], fr[0][y, x], v, y, x))
        cv2.circle(Mm, (int(x), int(y)), rmin, 0, -1)
        yy, xx = Mm.shape[0] - y, Mm.shape[1] - x          # le pic symétrique
        cv2.circle(Mm, (int(xx) % Mm.shape[1], int(yy) % Mm.shape[0]), rmin, 0, -1)
    return out


def _reduit(a, b):
    """Réduction de Gauss d'une base 2D (vecteurs les plus courts)."""
    a, b = np.array(a, float), np.array(b, float)
    for _ in range(20):
        if a @ a > b @ b:
            a, b = b, a
        m = round((a @ b) / (a @ a))
        if m == 0:
            break
        b = b - m * a
    return a, b


def reseau_local(ink, x0, y0, S, pmin=7.0, pmax=110.0):
    """Base (e1, e2) en pixels de la grille des cases dans l'imagette, ou None."""
    P = ink[y0:y0 + S, x0:x0 + S]
    if P.shape != (S, S) or P.std() < 0.03:
        return None
    Z = 2 * S
    F = np.fft.fftshift(np.fft.fft2((P - P.mean()) * _hann(S), s=(Z, Z)))
    M = np.abs(F)
    f = np.fft.fftshift(np.fft.fftfreq(Z))
    fy, fx = np.meshgrid(f, f, indexing="ij")
    r = np.hypot(fx, fy)
    M[(r < 1.0 / pmax) | (r > 1.0 / pmin)] = 0
    M[fy < 0] = 0
    M[(fy == 0) & (fx < 0)] = 0
    pk = _pics(M, (fy, fx))
    if len(pk) < 2:
        return None

    def mag(v):
        x, y = v[0] * Z + Z // 2, v[1] * Z + Z // 2
        if v[1] < 0 or (v[1] == 0 and v[0] < 0):
            x, y = -v[0] * Z + Z // 2, -v[1] * Z + Z // 2
        xi, yi = int(round(x)), int(round(y))
        if not (1 <= xi < Z - 1 and 1 <= yi < Z - 1):
            return 0.0
        return float(np.abs(F[yi - 1:yi + 2, xi - 1:xi + 2]).max())

    a = np.array(pk[0][:2])
    b = None
    for q in pk[1:]:
        v = np.array(q[:2])
        if abs(a[0] * v[1] - a[1] * v[0]) / (np.linalg.norm(a) * np.linalg.norm(v)) > 0.5:
            b = v
            break
    if b is None:
        return None
    a, b = _reduit(a, b)
    # sous-réseau : si un demi-vecteur porte autant d'énergie, la vraie grille est plus fine
    for _ in range(3):
        ref = 0.35 * min(mag(a), mag(b))
        cand = [(mag(v), v) for v in (a / 2, b / 2, (a + b) / 2, (a - b) / 2) if np.linalg.norm(v) > 1.0 / pmax]
        cand = [cv for cv in cand if cv[0] > ref]
        if not cand:
            break
        v = max(cand, key=lambda cv: cv[0])[1]
        # remplacer le vecteur de la base le plus « parallèle » au nouveau
        if abs(v[0] * a[1] - v[1] * a[0]) < abs(v[0] * b[1] - v[1] * b[0]):
            a, b = _reduit(b, v)
        else:
            a, b = _reduit(a, v)
    Fm = np.array([a, b])
    if abs(np.linalg.det(Fm)) < 1e-9:
        return None
    E = np.linalg.inv(Fm)                       # colonnes : e1, e2 (pixels)
    e1, e2 = E[:, 0], E[:, 1]
    if e1[0] * e2[1] - e1[1] * e2[0] < 0:       # main directe (x droite, y bas), comme le dessin
        e1, e2 = e2, e1
    return e1, e2


# ----------------------------------------------------------------------------- 3-4. calage et lecture
def _echantillons(ink, pts, e1, e2, demi, n=4):
    """Encre moyenne autour de chaque point : petite grille n × n couvrant ±demi (en cases) le long de e1, e2."""
    t = (np.arange(n) + 0.5) / n * 2 - 1
    s1, s2 = np.meshgrid(t * demi, t * demi)
    off = s1.ravel()[:, None] * e1[None, :] + s2.ravel()[:, None] * e2[None, :]
    P = pts[:, None, :] + off[None, :, :]
    mx = P[..., 0].astype(np.float32)
    my = P[..., 1].astype(np.float32)
    v = cv2.remap(ink, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=-1)
    bad = (v < 0).any(1)
    v = v.mean(1)
    v[bad] = np.nan
    return v


def _grille(o, e1, e2, nm, nn):
    m, n = np.meshgrid(np.arange(-nm, nm + 1), np.arange(-nn, nn + 1))   # n : lignes (e2), m : colonnes (e1)
    return m, n


def lire_imagette(ink, cx, cy, e1, e2, lut, rayon_cases=4):
    """Cale la grille autour de (cx, cy) et lit les fenêtres. Rend une liste de (taille, face, J, I, x, y)."""
    R = rayon_cases
    m, n = np.meshgrid(np.arange(-R, R + 1), np.arange(-R, R + 1))   # coins : (n, m)
    st, tt = np.meshgrid(np.arange(8) / 8, np.arange(8) / 8)
    O = np.array([cx, cy])[None, :] + st.reshape(-1, 1) * e1 + tt.reshape(-1, 1) * e2       # (64, 2)
    C_all = O[:, None, None, :] + m[None, ..., None] * e1 + n[None, ..., None] * e2       # (64, 2R+1, 2R+1, 2)
    Hm_all = (C_all[:, :, :-1] + C_all[:, :, 1:]) / 2
    Vm_all = (C_all[:, :-1, :] + C_all[:, 1:, :]) / 2
    nb = 64
    vc_all = _echantillons(ink, C_all.reshape(-1, 2), e1, e2, 0.08, 3).reshape(nb, -1)
    vh_all = _echantillons(ink, Hm_all.reshape(-1, 2), e1, e2, 0.22).reshape(nb, -1)
    vv_all = _echantillons(ink, Vm_all.reshape(-1, 2), e1, e2, 0.22).reshape(nb, -1)
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            sc = np.nanmean(np.concatenate([vh_all, vv_all], 1), 1) - 3 * np.nanmean(vc_all, 1)
            bad = np.isnan(vc_all).mean(1) > 0.5
    sc[bad | np.isnan(sc)] = -np.inf
    k = int(np.argmax(sc))
    if not np.isfinite(sc[k]):
        return []
    C = C_all[k]
    best = (sc[k], O[k], C, vh_all[k].reshape(Hm_all.shape[1:3]), vv_all[k].reshape(Vm_all.shape[1:3]),
            vc_all[k].reshape(C.shape[:2]))
    _, o, C, vh, vv, vc = best
    vals = np.concatenate([vh.ravel(), vv.ravel()])
    vals = vals[~np.isnan(vals)]
    if len(vals) < 20:
        return []
    # seuil : milieu entre les deux familles (Otsu sur les milieux de côtés)
    hi, lo = np.percentile(vals, 85), np.percentile(vals, 10)
    if hi - lo < 0.06:
        return []
    thr = lo + 0.5 * (hi - lo)
    marge = 0.18 * (hi - lo)
    bh = vh > thr
    bv = vv > thr
    sure_h = np.abs(vh - thr) > marge
    sure_v = np.abs(vv - thr) > marge
    coin_ok = vc < lo + 0.35 * (hi - lo)
    nc = 2 * R                                                        # cases par côté
    code = np.zeros((nc, nc), np.uint64)
    ok = np.zeros((nc, nc), bool)
    for r in range(nc):
        for q in range(nc):
            N, S_, O, E = bh[r, q], bh[r + 1, q], bv[r, q], bv[r, q + 1]
            sure = sure_h[r, q] and sure_h[r + 1, q] and sure_v[r, q] and sure_v[r, q + 1]
            sure = sure and coin_ok[r, q] and coin_ok[r, q + 1] and coin_ok[r + 1, q] and coin_ok[r + 1, q + 1]
            nb = int(N) + int(E) + int(S_) + int(O)
            ok[r, q] = sure and nb % 2 == 0
            code[r, q] = int(N) | int(E) << 1 | int(S_) << 2 | int(O) << 3
    votes = []
    for r in range(nc - K + 1):
        for q in range(nc - K + 1):
            if not ok[r:r + K, q:q + K].all():
                continue
            key = int(CH.cle_fenetre(code[r:r + K, q:q + K]))
            hit = lut.get(key)
            if hit is None:
                continue
            t, f, j, i, rot = hit
            jj, ii = _coins_tournes(rot)
            # coin observé (r + a, q + b) -> coin d'origine (j + jj[a, b], i + ii[a, b])
            votes.append((t, f, rot, j + jj[0, 0] - 0, i + ii[0, 0], r, q, j, i))
    if not votes:
        return []
    # accord : même taille, même rotation, même translation (coin observé (0, 0) -> coin d'origine)
    def origine(v):
        t, f, rot, _, _, r, q, j, i = v
        jj, ii = _coins_tournes(rot)
        # transformation affine entière : obs (r', q') -> orig ; on l'exprime par l'image de (0, 0)
        # en inversant la rotation sur la fenêtre de référence
        A = _rot_entiere(rot)
        oj, oi = np.array([j, i]) + np.array([jj[0, 0], ii[0, 0]]) - A @ np.array([r, q])
        return (t, rot, int(oj), int(oi))
    cnt = Counter(origine(v) for v in votes)
    (t, rot, oj, oi), nv = cnt.most_common(1)[0]
    if nv < 2 and len(votes) > 1:
        return []
    A = _rot_entiere(rot)
    out = []
    used = np.zeros((nc + 1, nc + 1), bool)
    for v in votes:
        if origine(v) == (t, rot, oj, oi):
            _, _, _, _, _, r, q, _, _ = v
            used[r:r + K + 1, q:q + K + 1] = True
    for r, q in zip(*np.nonzero(used)):
        J, I = np.array([oj, oi]) + A @ np.array([r, q])
        x, y = C[r, q]
        out.append((t, int(J), int(I), float(x), float(y), nv))
    return out


def _rot_entiere(rot):
    """Matrice entière : déplacement observé (dr, dq) -> déplacement d'origine (dj, di), vue tournée de rot
    quarts de tour horaires (np.rot90(w, -rot))."""
    # un quart de tour horaire : obs[a, b] = orig[k-1-b, a]  => orig (j, i) = (-b, a) + cte
    M1 = np.array([[0, -1], [1, 0]])
    return np.linalg.matrix_power(M1, rot % 4)


# ----------------------------------------------------------------------------- 5. balayage de l'image
def lire(gray, lut, taille=None, pas_imagette=None):
    """Rend une liste de détections (taille, J, I, x, y, votes) sur toute l'image."""
    ink = carte_encre(gray)
    g = cv2.GaussianBlur(gray.astype(np.float32), (0, 0), 1.0)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1)
    h, w = gray.shape
    S = taille or 160
    st = pas_imagette or S // 2
    det = []
    for y0 in range(0, h - S + 1, st):
        for x0 in range(0, w - S + 1, st):
            for e1, e2 in reseau_bords(g, gx, gy, x0, y0, S)[:6]:
                p = math.sqrt(abs(e1[0] * e2[1] - e1[1] * e2[0]))
                R = 3 if p > S / 5 else 4
                r = lire_imagette(ink, x0 + S / 2, y0 + S / 2, e1, e2, lut, R)
                if r:
                    det += r
                    break
    return det, ink


def regrouper(det):
    """Une position par coin : médiane des détections ; taille du kit par vote."""
    if not det:
        return None, {}
    taille = Counter(d[0] for d in det).most_common(1)[0][0]
    pts = defaultdict(list)
    for t, J, I, x, y, nv in det:
        if t == taille:
            pts[(J, I)].append((x, y))
    return taille, {k: np.median(np.array(v), 0) for k, v in pts.items()}


# ----------------------------------------------------------------------------- 6. affinage
def affine_coins(gray, pts_img, pts_feuille, tex, geo, H, demi_px=None, r=4, seuil=0.6):
    """Affine chaque coin par corrélation avec le dessin attendu (texture de la feuille warpée par H).
    tex : image de la feuille (gris), geo = (x0, y0, mm/px x, mm/px y) ; H : feuille (mm) -> image."""
    x0, y0, sx, sy = geo
    T = np.array([[sx, 0, x0 + 0.5 * sx], [0, sy, y0 + 0.5 * sy], [0, 0, 1.0]])   # px texture -> mm
    g = gray.astype(np.float32)
    texf = tex.astype(np.float32)
    out_i, out_f, sc = [], [], []
    h, w = gray.shape
    for X, x in zip(pts_feuille, pts_img):
        u = H @ np.array([X[0], X[1], 1.0])
        u = u[:2] / u[2]
        # taille du gabarit : environ une case autour du coin
        if demi_px is None:
            d = H @ np.array([X[0] + 1.0, X[1], 1.0])
            d2 = H @ np.array([X[0], X[1] + 1.0, 1.0])
            mmpx = max(np.linalg.norm(d[:2] / d[2] - u), np.linalg.norm(d2[:2] / d2[2] - u))
            hw = int(np.clip(mmpx * 7, 8, 40))
        else:
            hw = demi_px
        if not (hw + r + 2 < u[0] < w - hw - r - 2 and hw + r + 2 < u[1] < h - hw - r - 2):
            continue
        A = np.array([[1, 0, hw - u[0]], [0, 1, hw - u[1]], [0, 0, 1.0]]) @ H @ T
        tpl = cv2.warpPerspective(texf, A, (2 * hw + 1, 2 * hw + 1), flags=cv2.INTER_AREA if False else cv2.INTER_LINEAR,
                                  borderMode=cv2.BORDER_CONSTANT, borderValue=-1)
        if (tpl < 0).any() or tpl.std() < 5:
            continue
        tpl = cv2.GaussianBlur(tpl, (0, 0), 0.8)
        cx, cy = int(round(u[0])), int(round(u[1]))
        win = g[cy - hw - r:cy + hw + r + 1, cx - hw - r:cx + hw + r + 1]
        res = cv2.matchTemplate(win, tpl, cv2.TM_CCOEFF_NORMED)
        _, mv, _, ml = cv2.minMaxLoc(res)
        if mv < seuil:
            continue
        px, py = ml
        if not (0 < px < res.shape[1] - 1 and 0 < py < res.shape[0] - 1):
            continue
        # sommet de parabole
        def sub(a, b, c):
            den = a - 2 * b + c
            return 0.0 if abs(den) < 1e-9 else 0.5 * (a - c) / den
        dx = sub(res[py, px - 1], res[py, px], res[py, px + 1])
        dy = sub(res[py - 1, px], res[py, px], res[py + 1, px])
        # le gabarit est centré sur u : le meilleur déplacement est (px - r + dx, py - r + dy)
        ux = cx + (px - r + dx)
        uy = cy + (py - r + dy)
        out_i.append((ux, uy))
        out_f.append(X)
        sc.append(mv)
    return np.array(out_i), np.array(out_f), np.array(sc)


# ----------------------------------------------------------------------------- 2 bis. réseau local par les bords
def _peigne(sig, pmin, pmax, binw):
    """Période (px) du signal 1D par somme harmonique du spectre (4 harmoniques)."""
    n = len(sig)
    Z = 1 << int(math.ceil(math.log2(n * 8)))
    F = np.abs(np.fft.rfft((sig - sig.mean()) * np.hanning(n), Z))
    best = (0, None)
    for p in np.arange(pmin, pmax, 0.05 * pmin):
        sc = 0
        for k in range(1, 5):
            f = k * binw / p * Z            # indice fréquentiel
            if f >= len(F) - 2:
                break
            i = int(round(f))
            sc += F[i - 1:i + 2].max()
        if sc > best[0]:
            best = (sc, p)
    if best[1] is None:
        return None, 0
    # affinage autour du meilleur
    p0 = best[1]
    for p in np.linspace(p0 * 0.96, p0 * 1.04, 41):
        sc = 0
        for k in range(1, 5):
            f = k * binw / p * Z
            if f >= len(F) - 2:
                break
            sc += np.interp(f, np.arange(len(F)), F)
        if sc > best[0]:
            best = (sc, p)
    return best[1], best[0] / (F.mean() * 4 + 1e-9)


def _famille(Gx, Gy, m, xx, yy, a_deg, hist, S, pmin, pmax, binw=0.5):
    idx = np.arange(a_deg - 6, a_deg + 7)
    w_ = hist[idx % 180]
    a_f = math.radians(float((idx * w_).sum() / max(w_.sum(), 1e-9)))
    n = np.array([math.cos(a_f), math.sin(a_f)])
    cosd = np.abs(Gx * n[0] + Gy * n[1]) / np.maximum(m, 1e-6)
    w = m * np.clip((cosd - 0.94) / 0.06, 0, 1)
    s = xx * n[0] + yy * n[1]
    sb = ((s + S) / binw).astype(int)
    sig = np.bincount(sb.ravel(), w.ravel(), int(2 * S / binw) + 1)
    nz = np.nonzero(sig)[0]
    if len(nz) < 10:
        return None
    sig = sig[nz[0]:nz[-1] + 1]
    p, q = _peigne(sig, pmin, min(pmax, S / 2.5), binw)
    if p is None:
        return None
    return n, p, q


def reseau_bords(gray_f, gx, gy, x0, y0, S, pmin=7.0, pmax=110.0):
    """Bases candidates (e1, e2) de la grille par les bords droits des pièces : familles de directions
    (pics de l'histogramme des orientations) et, pour chacune, la période des bords le long de la normale
    (tous les bords parallèles d'une case sont aux mêmes positions modulo le pas). Les pans à 45° font
    aussi une famille : on rend plusieurs bases, la lecture tranche."""
    Gx = gx[y0:y0 + S, x0:x0 + S]
    Gy = gy[y0:y0 + S, x0:x0 + S]
    m = np.hypot(Gx, Gy)
    if m.mean() < 2:
        return []
    ang = np.arctan2(Gy, Gx) % np.pi
    hist = np.bincount((ang / np.pi * 180).astype(int).ravel() % 180, m.ravel(), 180)
    hist = np.convolve(np.r_[hist[-5:], hist, hist[:5]], np.hanning(7), "same")[5:-5]
    pics = []
    h2 = hist.copy()
    for _ in range(3):
        a = int(np.argmax(h2))
        if h2[a] < 0.12 * hist.max():
            break
        pics.append(a)
        for d in range(-18, 19):
            h2[(a + d) % 180] = 0
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    xx -= S / 2
    yy -= S / 2
    fams = [f for f in (_famille(Gx, Gy, m, xx, yy, a, hist, S, pmin, pmax) for a in pics) if f is not None]
    out = []
    for u in range(len(fams)):
        for v in range(u + 1, len(fams)):
            (na, pa, qa), (nb, pb, qb) = fams[u], fams[v]
            if abs(na @ nb) > 0.9:
                continue
            da = np.array([-na[1], na[0]])
            db = np.array([-nb[1], nb[0]])
            for fa in (1, 0.5):
                for fb in (1, 0.5):
                    e1 = fa * pa * db / (db @ na)
                    e2 = fb * pb * da / (da @ nb)
                    if e1[0] * e2[1] - e1[1] * e2[0] < 0:
                        e2 = -e2
                    if math.sqrt(abs(e1[0] * e2[1] - e1[1] * e2[0])) < pmin:
                        continue
                    out.append((min(qa, qb) * (1.0 if fa == fb == 1 else 0.8), e1, e2))
    out.sort(key=lambda t: -t[0])
    return [(e1, e2) for _, e1, e2 in out]
