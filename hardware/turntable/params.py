"""Paramètres de la gamme (mm, degrés). Trois tailles : S (A5), M (A4, lancement), L (A3).

Repère : origine au centre du plateau tournant, au sol. Z vers le haut.
La caméra est toujours du côté +X et regarde vers -X : la boîte reste derrière l'objet sur toutes les photos.
Boîte 3 faces : dessous (plateau fixe), arrière (à -X), côté (à -Y).
Le module bras se fixe sur la face +Y du socle (rail + connecteur) et pivote autour d'un axe parallèle à Y
qui passe par (0, 0, PIVOT_Z). À 0° le téléphone est sur +X ; à 90° il est au-dessus.

Utiliser select("S" | "M" | "L") avant de lire les valeurs (M par défaut).
"""

SIZES = {
    #        boîte (prof, larg, haut)   plateau  case  rayon bras  axe/plateau  contrepoids  socle h
    "S": dict(FLOOR_X=148.0, FLOOR_Y=210.0, WALL_H=148.0, PLATTER_D=100.0, SQUARE=20.0,
              ARM_R=200.0, PIVOT_ABOVE_PLATTER=40.0, COUNTER_L=40.0, SOCLE_H=45.0),
    "M": dict(FLOOR_X=210.0, FLOOR_Y=297.0, WALL_H=210.0, PLATTER_D=160.0, SQUARE=30.0,
              ARM_R=300.0, PIVOT_ABOVE_PLATTER=60.0, COUNTER_L=50.0, SOCLE_H=50.0),
    "L": dict(FLOOR_X=297.0, FLOOR_Y=420.0, WALL_H=297.0, PLATTER_D=250.0, SQUARE=40.0,
              ARM_R=450.0, PIVOT_ABOVE_PLATTER=100.0, COUNTER_L=70.0, SOCLE_H=55.0),
}

# Communs à toutes les tailles
WALL = 3.0               # paroi du socle
PANEL_T = 3.0            # panneaux PVC de la boîte
SOCLE_MARGIN = 10.0      # débord du socle autour de la boîte
PLATTER_GAP = 8.0        # plateau tournant au-dessus du plateau fixe
PLATTER_T = 6.0
BEARING_H = 8.0
RING_T = 6.0
ARM_PROFILE = 20.0       # profilé alu 20x20
TOWER_W, TOWER_D = 40.0, 30.0
NEMA, NEMA_L = 42.3, 40.0
PHONE_W, PHONE_T, PHONE_H = 75.0, 8.0, 150.0   # téléphone en paysage : PHONE_H selon Y, PHONE_W selon Z
LENS_INSET = 20.0
RAIL_W, RAIL_H, RAIL_T = 80.0, 30.0, 8.0         # interface du module bras sur le socle
ELEVATION_DEG = 30.0

SIZE = None


def select(size):
    """Fixe la taille courante et recalcule les cotes dérivées."""
    global SIZE, FLOOR_X, FLOOR_Y, WALL_H, PLATTER_D, SQUARE, ARM_R, PIVOT_ABOVE_PLATTER, COUNTER_L, SOCLE_H
    global SOCLE_X, SOCLE_Y, FLOOR_Z, PLATTER_TOP_Z, PIVOT_Z, RING_D, ARM_PLANE_Y, TOWER_Y, RAIL_Y
    SIZE = size
    d = SIZES[size]
    FLOOR_X, FLOOR_Y, WALL_H = d["FLOOR_X"], d["FLOOR_Y"], d["WALL_H"]
    PLATTER_D, SQUARE, ARM_R = d["PLATTER_D"], d["SQUARE"], d["ARM_R"]
    PIVOT_ABOVE_PLATTER, COUNTER_L, SOCLE_H = d["PIVOT_ABOVE_PLATTER"], d["COUNTER_L"], d["SOCLE_H"]
    SOCLE_X = FLOOR_X + 2 * SOCLE_MARGIN
    SOCLE_Y = FLOOR_Y + 2 * SOCLE_MARGIN
    FLOOR_Z = SOCLE_H
    PLATTER_TOP_Z = FLOOR_Z + PANEL_T + PLATTER_GAP
    PIVOT_Z = PLATTER_TOP_Z + PIVOT_ABOVE_PLATTER
    RING_D = 0.9 * PLATTER_D
    RAIL_Y = SOCLE_Y / 2                      # face du socle qui reçoit le rail
    ARM_PLANE_Y = RAIL_Y + RAIL_T + 14.0      # plan du bras, hors de la boîte
    TOWER_Y = ARM_PLANE_Y + 30.0


select("M")
