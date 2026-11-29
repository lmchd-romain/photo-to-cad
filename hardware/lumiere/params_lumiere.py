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

T.select("M")

FLOOR_TOP = T.FLOOR_Z + T.PANEL_T          # dessus du plateau fixe (53)
WALL_TOP = FLOOR_TOP + T.WALL_H            # haut des murs (263)
X_BACK = -T.FLOOR_X / 2                    # face intérieure du mur arrière (-105)
Y_SIDE = -T.FLOOR_Y / 2                    # face intérieure du mur de côté (-148,5)

# Point visé par tous les spots : centre d'un objet de 80 mm de haut posé sur le plateau tournant
CIBLE_H = 40.0
CIBLE = (0.0, 0.0, T.PLATTER_TOP_Z + CIBLE_H)

# Corniche : profilé posé sur le haut des murs, en surplomb vers l'intérieur
CORN_H = 28.0          # hauteur au-dessus du mur
CORN_P = 36.0          # porte-à-faux vers l'intérieur
CORN_T = 2.0           # épaisseur de paroi
CORN_LEVRE = 12.0      # lèvre anti-éblouissement côté intérieur
COB_Z = WALL_TOP + 6.0 # niveau du ruban COB (sous le capot)

# Spot : LED sur étoile Ø 20, dissipateur et pare-soleil imprimé
SPOT_D = 22.0
SPOT_L = 20.0
SPOT_DEMI_ANGLE = 32.0  # coupure du pare-soleil (demi-angle) : couvre un objet de 15 cm, laisse la caméra hors du faisceau

# Mât avant droit (inserts M4 de la face +X du socle, près du coin +Y)
MAT_X, MAT_Y = T.SOCLE_X / 2 - 5.0, 150.0   # y <= 155 : hors du plan du bras (170,5 à 190,5)
MAT_D = 10.0
MAT_TOP = WALL_TOP + 12.0

# Palets rasants posés dans les coins du plateau fixe (hors du plateau tournant)
PALET_D = 26.0
PALET_H = 32.0
RASANT_Z = FLOOR_TOP + 25.0                 # 20 mm au-dessus du plateau tournant : lumière à 7° sur le plateau

# Bandeau d'appoint sur le bras (option Pro), sous le téléphone, repère du bras à 0°
D3_X = T.ARM_R - 30.0
D3_Z = T.PIVOT_Z - 80.0
D3_W, D3_H = 110.0, 22.0

# Carte lumière dans le socle (sous le mur arrière, port 2 du bus d'accessoires)
CARTE = dict(sx=70.0, sy=50.0, sz=14.0, cx=-70.0, cy=40.0)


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


def sources(cible=CIBLE):
    """Liste des sources du module piloté, taille M, en repère CAO.

    Rangée haute (photometric stereo, élévation 45-60°) : B1-B3 dans la corniche arrière,
    C1-C2 dans la corniche de côté, M1 en haut du mât.
    Rangée rasante (ombres, relief fin, élévation < 10°) : R1-R3 en palets dans les coins, R4 en bas du mât.
    Diffus : D1 corniche arrière, D2 corniche de côté, D3 bandeau d'appoint sur le bras (option).
    """
    zc = WALL_TOP + 6.0                    # LED des spots hauts, dans la corniche
    xin = X_BACK + CORN_P * 0.55          # spot logé sous le surplomb, en retrait du bord
    yin = Y_SIDE + CORN_P * 0.55
    spots = [
        ("B1", "haute", (xin, -100.0, zc), "corniche_arriere"),
        ("B2", "haute", (xin, 0.0, zc), "corniche_arriere"),
        ("B3", "haute", (xin, 100.0, zc), "corniche_arriere"),
        ("C1", "haute", (-30.0, yin, zc), "corniche_cote"),
        ("C2", "haute", (70.0, yin, zc), "corniche_cote"),
        ("M1", "haute", (MAT_X - 4.0, MAT_Y - 4.0, WALL_TOP + 2.0), "mat"),
        ("R1", "rasante", (X_BACK + 13.0, Y_SIDE + 13.0, RASANT_Z), "palet"),
        ("R2", "rasante", (X_BACK + 13.0, -Y_SIDE - 13.0, RASANT_Z), "palet"),
        ("R3", "rasante", (-X_BACK - 13.0, Y_SIDE + 13.0, RASANT_Z), "palet"),
        ("R4", "rasante", (MAT_X - 4.0, MAT_Y - 4.0, RASANT_Z), "mat"),
    ]
    out = []
    for sid, rang, pos, support in spots:
        vis = cible if rang == "haute" else (0.0, 0.0, T.PLATTER_TOP_Z)
        out.append(dict(id=sid, type="spot", rangee=rang, support=support, pos=pos, axe=_vers(pos, vis)))
    out += [
        dict(id="D1", type="diffus", rangee="diffus", support="corniche_arriere",
             pos=(xin, 0.0, COB_Z), axe=(0.5, 0.0, -0.866), longueur=T.FLOOR_Y - 20),
        dict(id="D2", type="diffus", rangee="diffus", support="corniche_cote",
             pos=(0.0, yin, COB_Z), axe=(0.0, 0.5, -0.866), longueur=T.FLOOR_X - 20),
        dict(id="D3", type="diffus", rangee="diffus", support="bras",
             pos=(D3_X, 0.0, D3_Z), axe=_vers((D3_X, 0.0, D3_Z), (0.0, 0.0, T.PIVOT_Z)), longueur=D3_W),
    ]
    return out


# Mise à l'échelle S / M / L : positions proportionnelles aux cotes de la boîte (tableau de la gamme)
TAILLES = {
    "S": dict(boite=(148.0, 210.0, 148.0), plateau_d=100.0, bras_r=200.0, pivot=40.0),
    "M": dict(boite=(T.FLOOR_X, T.FLOOR_Y, T.WALL_H), plateau_d=T.PLATTER_D, bras_r=T.ARM_R, pivot=T.PIVOT_ABOVE_PLATTER),
    "L": dict(boite=(297.0, 420.0, 297.0), plateau_d=250.0, bras_r=450.0, pivot=100.0),
}
