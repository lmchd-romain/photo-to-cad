"""Le code du motif : un champ de bits posé sur les coins d'une grille de cases.

Grille dépliée de 40 × 40 cases (20 par face et par côté), pas p = C / 20 (S 8 mm, M 12 mm, L 18 mm).
Coordonnées dépliées (u, v) en mm, celles de la trame v1.1 : sol (X, Y), mur arrière (X, D + Z), côté (−Z, Y).
Coin (j, i) en (u, v) = (−C + i·p, 2C − j·p) : j croît vers le bas du dessin, comme dans le SVG du motif.
  case (j, i), i = 0..39, j = 0..39 : mur arrière = i ≥ 20, j < 20 ; sol = i ≥ 20, j ≥ 20 ; côté = i < 20, j ≥ 20.
Bras de la case (j, i) (règle zd-2) : N = c[j, i] ^ c[j, i+1], S = c[j+1, i] ^ c[j+1, i+1],
O = c[j, i] ^ c[j+1, i], E = c[j, i+1] ^ c[j+1, i+1]. Chaque case a 0, 2 ou 4 bras.

Contraintes (les deux premières sont celles du motif zd-2 de Tangify) :
  1. pas de fût droit (case à deux bras opposés) ;
  2. aucune fenêtre 3 × 3 toute vide ou toute en croix ;
  3. pas de moulinet : aucune fenêtre alignée (2 × 2 ou 4 × 4 autour d'un coin, 3 × 3 autour d'une case)
     qui tourne d'un quart de tour sans avoir de miroir ;
  4. code : chaque fenêtre 4 × 4 d'une même face est unique dans les trois tailles réunies, rotations
     comprises, et ne ressemble à aucune autre à moins de DMIN bras près.
"""
import numpy as np

N_CASES, K = 40, 4
FACES = {"arriere": (0, 20, 20, 40), "plateau_fixe": (20, 40, 20, 40), "cote": (20, 40, 0, 20)}  # j0, j1, i0, i1
GRAINES = {"S": 20261131, "M": 20261130, "L": 20261132}


def bras(c):
    """c : (m+1, n+1) -> (m, n, 4) bras N E S O."""
    N = c[:-1, :-1] ^ c[:-1, 1:]
    S = c[1:, :-1] ^ c[1:, 1:]
    O = c[:-1, :-1] ^ c[1:, :-1]
    E = c[:-1, 1:] ^ c[1:, 1:]
    return np.stack([N, E, S, O], -1).astype(np.uint8)


def code4(a):
    """bras -> code de case sur 4 bits (N=1, E=2, S=4, O=8)."""
    return (a[..., 0] | a[..., 1] << 1 | a[..., 2] << 2 | a[..., 3] << 3).astype(np.uint64)


def tourne_code(cd, q=1):
    """Code de case après q quarts de tour horaires (N->E->S->O)."""
    cd = cd.astype(np.uint64)
    for _ in range(q % 4):
        cd = ((cd << np.uint64(1)) | (cd >> np.uint64(3))) & np.uint64(15)
    return cd


def cles(cd, k=K):
    """Clé 64 bits de chaque fenêtre k × k (k = 4) : cases lues ligne par ligne. cd : (m, n) codes."""
    m, n = cd.shape
    out = np.zeros((m - k + 1, n - k + 1), np.uint64)
    for a in range(k):
        for b in range(k):
            out = (out << np.uint64(4)) | cd[a:m - k + 1 + a, b:n - k + 1 + b]
    return out


def cle_fenetre(w):
    """w : (k, k) codes de case -> clé."""
    out = np.uint64(0)
    for x in w.ravel():
        out = (out << np.uint64(4)) | np.uint64(x)
    return out


def rot_fenetre(w, q=1):
    """Fenêtre de codes (k, k) tournée de q quarts de tour horaires."""
    for _ in range(q % 4):
        w = tourne_code(np.rot90(w, -1), 1)
    return w


def miroir_fenetre(w):
    """Miroir gauche-droite : E <-> O."""
    w = w[:, ::-1].astype(np.uint64)
    n, e, s, o = (w >> np.uint64(0)) & np.uint64(1), (w >> np.uint64(1)) & np.uint64(1), (w >> np.uint64(2)) & np.uint64(1), (w >> np.uint64(3)) & np.uint64(1)
    return n | o << np.uint64(1) | s << np.uint64(2) | e << np.uint64(3)


def chirale_tournante(w):
    """Moulinet : la fenêtre tourne d'un quart de tour sans changer, et aucun de ses miroirs ne la redonne.
    Les croix (joint « \\ » fixe) changent au quart de tour : une fenêtre qui en contient ne tourne pas."""
    if (w == 15).any():
        return False
    if not np.array_equal(rot_fenetre(w), w):
        return False
    m = miroir_fenetre(w)
    return not any(np.array_equal(rot_fenetre(m, q), w) for q in range(4))


def defauts(c):
    """Masque des cases fautives (contraintes 1 à 3)."""
    a = bras(c)
    nb = a.sum(-1)
    m, n = nb.shape
    bad = np.zeros((m, n), bool)
    bad |= (nb == 2) & (((a[..., 0] & a[..., 2]) == 1) | ((a[..., 1] & a[..., 3]) == 1))
    from numpy.lib.stride_tricks import sliding_window_view as sw
    v0 = sw(nb == 0, (3, 3)).all((-1, -2))
    v4 = sw(nb == 4, (3, 3)).all((-1, -2))
    for j, i in zip(*np.nonzero(v0 | v4)):
        bad[j:j + 3, i:i + 3] = True
    cd = code4(a)
    for k in (2, 3, 4):
        for j in range(m - k + 1):
            for i in range(n - k + 1):
                if chirale_tournante(cd[j:j + k, i:i + k]):
                    bad[j:j + k, i:i + k] = True
    return bad


def fenetres_face(c):
    """{face: (clés (fj, fi), codes)} pour les fenêtres 4 × 4 entièrement dans une face."""
    cd = code4(bras(c))
    out = {}
    for f, (j0, j1, i0, i1) in FACES.items():
        out[f] = cles(cd[j0:j1, i0:i1])
    return out, cd


def toutes_cles(champs):
    """Liste (clé, taille, face, j, i, q) de toutes les fenêtres, rotations comprises (q quarts de tour)."""
    rows = []
    for t, c in champs.items():
        cd = code4(bras(c))
        for f, (j0, j1, i0, i1) in FACES.items():
            sub = cd[j0:j1, i0:i1]
            for q in range(4):
                r = rot_fenetre(sub, q)
                kk = cles(r)
                # la fenêtre (a, b) de la face tournée correspond à la fenêtre d'origine :
                for a in range(kk.shape[0]):
                    for b in range(kk.shape[1]):
                        rows.append((int(kk[a, b]), t, f, a, b, q))
    return rows


# ----------------------------------------------------------------------------- version rapide (génération)
def _rot_vec(W):
    """W : (..., k, k) codes -> tournés d'un quart de tour horaire."""
    return tourne_code(np.rot90(W, -1, axes=(-2, -1)), 1)


def defauts_rapides(c):
    from numpy.lib.stride_tricks import sliding_window_view as sw
    a = bras(c)
    nb = a.sum(-1)
    m, n = nb.shape
    bad = np.zeros((m, n), bool)
    bad |= (nb == 2) & (((a[..., 0] & a[..., 2]) == 1) | ((a[..., 1] & a[..., 3]) == 1))
    v = sw(nb == 0, (3, 3)).all((-1, -2)) | sw(nb == 4, (3, 3)).all((-1, -2))
    cd = code4(a)
    for k in (2, 3, 4):
        W = sw(cd, (k, k))
        sym = (W == _rot_vec(W)).all((-1, -2)) & ~(W == 15).any((-1, -2))
        for j, i in zip(*np.nonzero(sym)):
            if chirale_tournante(cd[j:j + k, i:i + k]):
                v_ = np.zeros_like(v)  # noqa
                bad[j:j + k, i:i + k] = True
    for j, i in zip(*np.nonzero(v)):
        bad[j:j + 3, i:i + 3] = True
    return bad


def doublons(champs):
    """Fenêtres en double (rotations comprises) : liste de (taille, j_coin, i_coin) du coin haut-gauche."""
    allk, refs = [], []
    for t, c in champs.items():
        cd = code4(bras(c))
        for f, (j0, j1, i0, i1) in FACES.items():
            sub = cd[j0:j1, i0:i1]
            from numpy.lib.stride_tricks import sliding_window_view as sw
            W = sw(sub, (K, K))                          # (17, 17, 4, 4)
            ks = []
            for q in range(4):
                ks.append(cles_vec(W))
                W = _rot_vec(W)
            ks = np.stack(ks, -1)                        # (17, 17, 4)
            allk.append(ks.reshape(-1, 4))
            jj, ii = np.mgrid[0:ks.shape[0], 0:ks.shape[1]]
            refs += [(t, j0 + a, i0 + b) for a, b in zip(jj.ravel(), ii.ravel())]
    A = np.concatenate(allk)
    u, cnt = np.unique(A.ravel(), return_counts=True)
    c0 = cnt[np.searchsorted(u, A[:, 0])]
    return [refs[x] for x in np.nonzero(c0 > 1)[0]], A, refs


def cles_vec(W):
    out = np.zeros(W.shape[:-2], np.uint64)
    k = W.shape[-1]
    for a in range(k):
        for b in range(k):
            out = (out << np.uint64(4)) | W[..., a, b].astype(np.uint64)
    return out


def _cout(champs, t=None, cache=None):
    """Cases fautives + 3 × fenêtres en double (tous champs)."""
    nb = 0
    for k, c in champs.items():
        if t is not None and k != t and cache is not None:
            nb += cache[k]
            continue
        b = defauts_rapides(c)
        b[:20, :20] = False          # la zone inutilisée (i < 20, j < 20) n'a pas de contrainte
        nb += int(b.sum())
    return nb + 3 * len(doublons(champs)[0])


def generer(tailles=("S", "M", "L"), q=0.3, iters=60000, seed=7, log=print):
    """Recherche locale : on retourne un coin d'une case fautive ou d'une fenêtre en double, en général celui
    (parmi 4 tirés) qui fait le plus baisser le coût, parfois un coin au hasard pour sortir des impasses."""
    import random, time
    rnd = random.Random(seed)
    champs = {}
    for t in tailles:
        r = random.Random(GRAINES[t])
        c = np.zeros((N_CASES + 1, N_CASES + 1), np.uint8)
        for j in range(N_CASES + 1):
            for i in range(N_CASES + 1):
                c[j, i] = ((i + j) % 2) ^ (r.random() < q)
        champs[t] = c
    t0 = time.time()
    for it in range(iters):
        bads = {}
        for t, c in champs.items():
            b = defauts_rapides(c)
            b[:20, :20] = False
            bads[t] = b
        nbad = sum(int(b.sum()) for b in bads.values())
        dup = doublons(champs)[0]
        if it % 100 == 0:
            log(f"  it {it} : cases fautives {nbad}, fenêtres en double {len(dup)} ({time.time() - t0:.0f} s)")
        if not nbad and not dup:
            return champs, it
        cand = []
        if nbad:
            t = rnd.choice([t for t in champs if bads[t].any()])
            js, is_ = np.nonzero(bads[t])
            r = rnd.randrange(len(js))
            cand += [(t, js[r] + dj, is_[r] + di) for dj in (0, 1) for di in (0, 1)]
        if dup:
            t, j0, i0 = rnd.choice(dup)
            cand += [(t, j0 + rnd.randrange(K + 1), i0 + rnd.randrange(K + 1)) for _ in range(4)]
        if rnd.random() < 0.1:
            t, j, i = rnd.choice(cand)
        else:
            cache = {k: int(bads[k].sum()) for k in champs}
            best = []
            for t, j, i in cand:
                champs[t][j, i] ^= 1
                best.append((_cout(champs, t, cache), rnd.random(), t, j, i))
                champs[t][j, i] ^= 1
            _, _, t, j, i = min(best)
        champs[t][j, i] ^= 1
    raise RuntimeError("le champ n'a pas convergé")


def hamming_min(A):
    """A : (N, 4) clés (q = 0..3). Distance mini (en bras) de chaque fenêtre à toute autre fenêtre, toutes rotations."""
    a0 = A[:, 0]
    allk = A.ravel()
    own = np.repeat(np.arange(len(A)), 4)
    out = np.full(len(A), 99)
    for s in range(0, len(a0), 256):
        x = a0[s:s + 256, None] ^ allk[None, :]
        # popcount 64 bits
        x = x - ((x >> np.uint64(1)) & np.uint64(0x5555555555555555))
        x = (x & np.uint64(0x3333333333333333)) + ((x >> np.uint64(2)) & np.uint64(0x3333333333333333))
        x = (x + (x >> np.uint64(4))) & np.uint64(0x0F0F0F0F0F0F0F0F)
        d = ((x * np.uint64(0x0101010101010101)) >> np.uint64(56)).astype(np.int64)
        d[own[None, :] == np.arange(s, s + d.shape[0])[:, None]] = 99
        out[s:s + 256] = d.min(1)
    return out
