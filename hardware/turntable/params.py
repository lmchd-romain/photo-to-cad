"""Paramètres de la gamme (mm, degrés). Trois tailles carrées : S 160, M 240 (lancement), L 360.
Les formats papier A5, A4 et A3 ne servent qu'à la version Starter à imprimer soi-même.

Repère : origine au centre du plateau tournant, au sol. Z vers le haut.
La caméra est toujours du côté +X et regarde vers -X : la boîte reste derrière l'objet sur toutes les photos.
Boîte 3 faces : dessous (plateau fixe), arrière (à -X), côté (à -Y).
Le module bras se fixe sur la face +Y du socle (rail + connecteur) et pivote autour d'un axe parallèle à Y
qui passe par (0, 0, PIVOT_Z). À 0° le téléphone est sur +X ; à 90° il est au-dessus.

Utiliser select("S" | "M" | "L") avant de lire les valeurs (M par défaut).
"""

SIZES = {
    #        boîte carrée (côté = hauteur des murs)   plateau rond  case  rayon bras  axe/plateau  contrepoids  socle h
    "S": dict(FLOOR_X=160.0, FLOOR_Y=160.0, WALL_H=160.0, PLATTER_D=100.0, SQUARE=20.0,
              ARM_R=200.0, PIVOT_ABOVE_PLATTER=40.0, COUNTER_L=40.0, SOCLE_H=45.0,
              PLATTER_T=6.0, SHAFT_D=8.0, BRG=(22.0, 8.0, 7.0), BRG_SPACING=14.0, MANUAL_SPACING=10.0,
              PULLEY_T=60, MOTOR_L=23.0, BELT_L=232, MOTOR_C=74.9, RING_W=8.0, MANUAL_BASE_H=35.0, MAX_LOAD_KG=1),
    "M": dict(FLOOR_X=240.0, FLOOR_Y=240.0, WALL_H=240.0, PLATTER_D=160.0, SQUARE=30.0,
              ARM_R=300.0, PIVOT_ABOVE_PLATTER=60.0, COUNTER_L=50.0, SOCLE_H=50.0,
              PLATTER_T=6.0, SHAFT_D=8.0, BRG=(22.0, 8.0, 7.0), BRG_SPACING=18.0, MANUAL_SPACING=10.0,
              PULLEY_T=100, MOTOR_L=34.0, BELT_L=400, MOTOR_C=137.6, RING_W=12.0, MANUAL_BASE_H=35.0, MAX_LOAD_KG=2),
    "L": dict(FLOOR_X=360.0, FLOOR_Y=360.0, WALL_H=360.0, PLATTER_D=250.0, SQUARE=40.0,
              ARM_R=450.0, PIVOT_ABOVE_PLATTER=100.0, COUNTER_L=70.0, SOCLE_H=55.0,
              PLATTER_T=8.0, SHAFT_D=12.0, BRG=(28.0, 12.0, 8.0), BRG_SPACING=22.0, MANUAL_SPACING=12.0,
              PULLEY_T=120, MOTOR_L=34.0, BELT_L=500, MOTOR_C=177.1, RING_W=16.0, MANUAL_BASE_H=40.0, MAX_LOAD_KG=5),
}

# Communs à toutes les tailles
WALL = 3.0               # paroi du socle
PANEL_T = 3.0            # panneaux PVC de la boîte
SOCLE_MARGIN = 10.0      # débord du socle autour de la boîte
PLATTER_GAP = 5.0        # dessus du plateau tournant au-dessus du plateau fixe
HOLE_CLEAR = 3.0         # jour radial entre plateau tournant et plateau fixe
HUB_D, HUB_L = 24.0, 14.0 # moyeu sous le plateau
NOTCHES = 36             # crans tous les 10 degrés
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
    global SIZE, SOCLE_X, SOCLE_Y, FLOOR_Z, PLATTER_TOP_Z, PIVOT_Z, ARM_PLANE_Y, TOWER_Y, RAIL_Y
    SIZE = size
    globals().update(SIZES[size])
    SOCLE_X = FLOOR_X + 2 * SOCLE_MARGIN
    SOCLE_Y = FLOOR_Y + 2 * SOCLE_MARGIN
    FLOOR_Z = SOCLE_H
    PLATTER_TOP_Z = FLOOR_Z + PANEL_T + PLATTER_GAP
    PIVOT_Z = PLATTER_TOP_Z + PIVOT_ABOVE_PLATTER
    RAIL_Y = SOCLE_Y / 2                      # face du socle qui reçoit le rail
    ARM_PLANE_Y = RAIL_Y + RAIL_T + 14.0      # plan du bras, hors de la boîte
    TOWER_Y = ARM_PLANE_Y + 30.0


select("M")
