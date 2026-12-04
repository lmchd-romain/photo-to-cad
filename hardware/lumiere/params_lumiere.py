"""Paramètres du module lumière (mm, degrés).

Deux repères :
- repère CAO (celui de hardware/turntable/params.py) : origine au centre du plateau tournant, au sol ;
  caméra toujours côté +X, mur arrière à -X, mur de côté à -Y, Z vers le haut ;
- repère boîte (celui des mires, boards/boards.json) : origine au coin intérieur avant-gauche du fond,
  X vers la droite, Y vers l'arrière, Z vers le haut. C'est le repère des métadonnées.

Passage CAO -> boîte : X_b = y + FLOOR_Y/2 ; Y_b = FLOOR_X/2 - x ; Z_b = z - FLOOR_TOP.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "turntable"))
import params as T  # noqa: E402  (cotes de la gamme)

# Constantes communes à toutes les tailles
CORN_H = 28.0          # corniche : hauteur au-dessus du mur
CORN_P = 36.0          # porte-à-faux vers l'intérieur
CORN_T = 2.0           # épaisseur de paroi
CORN_LEVRE = 12.0      # lèvre anti-éblouissement côté intérieur
SPOT_D = 22.0          # spot : LED sur étoile Ø 20, dissipateur et pare-soleil imprimé
SPOT_L = 20.0
SPOT_DEMI_ANGLE = 32.0 # coupure du pare-soleil des spots hauts (demi-angle) : couvre l'objet, caméra hors du faisceau
SPOT_DEMI_ANGLE_RASANT = 28.0  # spots rasants : couvre juste le plateau tournant (27,6° en M)
MAT_D = 10.0
PALET_D = 26.0
D3_W, D3_H = 110.0, 22.0


def select(taille):
    """Fixe la taille (S, M, L) et recalcule toutes les cotes du module à partir de la gamme."""
    global TAILLE, FLOOR_TOP, WALL_TOP, X_BACK, Y_SIDE, CIBLE_H, CIBLE, COB_Z, MAT_X, MAT_Y, MAT_TOP
    global RASANT_Z, PALET_H, D3_X, D3_Z, CARTE
    TAILLE = taille
    T.select(taille)
    FLOOR_TOP = T.FLOOR_Z + T.PANEL_T          # dessus du plateau fixe
    WALL_TOP = FLOOR_TOP + T.WALL_H            # haut des murs
    X_BACK = -T.FLOOR_X / 2                    # face intérieure du mur arrière
    Y_SIDE = -T.FLOOR_Y / 2                    # face intérieure du mur de côté
    # Point visé par les spots hauts : à 1/6 de la hauteur des murs au-dessus du plateau tournant (40 mm en M)
    CIBLE_H = T.WALL_H / 6
    CIBLE = (0.0, 0.0, T.PLATTER_TOP_Z + CIBLE_H)
    COB_Z = WALL_TOP + 6.0                     # ruban COB sous le capot de la corniche
    # Mât au coin avant droit du socle (+X, +Y), sur deux inserts M4 ; hors du plan du bras (y >= ARM_PLANE_Y - 10)
    MAT_X, MAT_Y = T.SOCLE_X / 2 - 5.0, T.SOCLE_Y / 2 - 5.0
    assert MAT_Y + MAT_D / 2 < T.ARM_PLANE_Y - T.ARM_PROFILE / 2, "mât dans le plan du bras"
    MAT_TOP = WALL_TOP + 12.0
    # Spots rasants : à 1/12 de la hauteur des murs au-dessus du plateau tournant (20 mm en M, lumière à ~7°)
    RASANT_Z = T.PLATTER_TOP_Z + T.WALL_H / 12
    PALET_H = RASANT_Z - FLOOR_TOP + 7.0
    # Bandeau d'appoint sur le bras (option), sous le téléphone, repère du bras à 0°
    D3_X = T.ARM_R - 30.0
    D3_Z = T.PIVOT_Z - 80.0
    # Carte lumière dans le socle, sous le mur arrière (port 2 du bus d'accessoires)
    CARTE = dict(sx=70.0, sy=50.0, sz=14.0, cx=X_BACK + 45.0, cy=0.15 * T.FLOOR_Y)


select("M")


def cao_vers_boite(p):
    x, y, z = p
    return (round(y + T.FLOOR_Y / 2, 1), round(T.FLOOR_X / 2 - x, 1), round(z - FLOOR_TOP, 1))


def dir_cao_vers_boite(d):
    x, y, z = d
    return (round(y, 4), round(-x, 4), round(z, 4))


def _vers(a, b):
    v = [b[i] - a[i] for i in range(3)]
    n = math.sqrt(sum(c * c for c in v))
    return tuple(c / n for c in v)


def sources(cible=None):
    """Liste des sources du module piloté, taille M, en repère CAO.

    Rangée haute (photometric stereo, élévation 45-60°) : B1-B3 dans la corniche arrière,
    C1-C2 dans la corniche de côté, M1 en haut du mât.
    Rangée rasante (ombres, relief fin, élévation < 10°) : R1-R3 en palets dans les coins, R4 en bas du mât.
    Diffus : D1 corniche arrière, D2 corniche de côté, D3 bandeau d'appoint sur le bras (option).
    """
    cible = CIBLE if cible is None else cible
    zc = WALL_TOP + 6.0                    # LED des spots hauts, dans la corniche
    xin = X_BACK + CORN_P * 0.55          # spot logé sous le surplomb, en retrait du bord
    yin = Y_SIDE + CORN_P * 0.55
    spots = [
        ("B1", "haute", (xin, -0.34 * T.FLOOR_Y, zc), "corniche_arriere"),
        ("B2", "haute", (xin, 0.0, zc), "corniche_arriere"),
        ("B3", "haute", (xin, 0.34 * T.FLOOR_Y, zc), "corniche_arriere"),
        ("C1", "haute", (-0.12 * T.FLOOR_X, yin, zc), "corniche_cote"),
        ("C2", "haute", (0.33 * T.FLOOR_X, yin, zc), "corniche_cote"),
        ("M1", "haute", (MAT_X - 4.0, MAT_Y - 4.0, WALL_TOP + 2.0), "mat"),
        ("R1", "rasante", (X_BACK + 13.0, Y_SIDE + 13.0, RASANT_Z), "palet"),
        ("R2", "rasante", (X_BACK + 13.0, -Y_SIDE - 13.0, RASANT_Z), "palet"),
        ("R3", "rasante", (-X_BACK - 13.0, Y_SIDE + 13.0, RASANT_Z), "palet"),
        ("R4", "rasante", (MAT_X - 4.0, MAT_Y - 4.0, RASANT_Z), "mat"),
    ]
    out = []
    for sid, rang, pos, support in spots:
        vis = cible if rang == "haute" else (0.0, 0.0, T.PLATTER_TOP_Z)
        out.append(dict(id=sid, type="spot", rangee=rang, support=support, pos=pos, axe=_vers(pos, vis),
                        demi_angle=SPOT_DEMI_ANGLE if rang == "haute" else SPOT_DEMI_ANGLE_RASANT))
    out += [
        dict(id="D1", type="diffus", rangee="diffus", support="corniche_arriere",
             pos=(xin, 0.0, COB_Z), axe=(0.5, 0.0, -0.866), longueur=T.FLOOR_Y - 20),
        dict(id="D2", type="diffus", rangee="diffus", support="corniche_cote",
             pos=(0.0, yin, COB_Z), axe=(0.0, 0.5, -0.866), longueur=T.FLOOR_X - 20),
        dict(id="D3", type="diffus", rangee="diffus", support="bras",
             pos=(D3_X, 0.0, D3_Z), axe=_vers((D3_X, 0.0, D3_Z), (0.0, 0.0, T.PIVOT_Z)), longueur=D3_W),
    ]
    return out
