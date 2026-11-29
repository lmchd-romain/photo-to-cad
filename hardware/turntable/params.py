"""Paramètres communs du prototype MVP (mm, degrés).

Repère : origine au centre du socle, au sol. Z vers le haut.
Le bras pivote autour d'un axe parallèle à Y qui passe par (0, 0, PIVOT_Z).
À 0° le téléphone est sur +X et regarde vers -X ; à 90° il est au-dessus.
"""

# Socle
BASE_D = 250.0
BASE_H = 50.0
WALL = 3.0

# Roulement lazy susan + plateau tournant
BEARING_H = 8.0
PLATTER_D = 200.0
PLATTER_T = 6.0
RING_D = 180.0          # couronne dentée GT2 sous le plateau
RING_T = 6.0
PLATTER_TOP_Z = BASE_H + BEARING_H + PLATTER_T   # 64

# Bras pivotant
PIVOT_ABOVE_PLATTER = 60.0
PIVOT_Z = PLATTER_TOP_Z + PIVOT_ABOVE_PLATTER     # 124
ARM_R = 300.0            # rayon caméra
ARM_PROFILE = 20.0       # profilé alu 20x20
ARM_PLANE_Y = -110.0     # plan du bras radial (hors du plateau, rayon 100)
COUNTER_L = 120.0        # bras de contrepoids

# Tour de pivot
TOWER_Y = -140.0
TOWER_W = 40.0           # selon X
TOWER_D = 30.0           # selon Y
TOWER_FOOT = 60.0        # patte de fixation sur le socle

# Moteurs
NEMA = 42.3
NEMA_L = 40.0

# Téléphone (encombrement indicatif)
PHONE_W, PHONE_T, PHONE_H = 75.0, 8.0, 150.0

# Pose d'affichage
ELEVATION_DEG = 30.0
