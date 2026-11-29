"""Paramètres communs du prototype MVP (mm, degrés).

Repère : origine au centre du plateau tournant, au sol. Z vers le haut.
La caméra est toujours du côté +X et regarde vers -X : la boîte reste derrière l'objet sur toutes les photos.
Boîte 3 faces : dessous (plateau fixe), arrière (à -X), côté (à -Y). Mêmes dimensions que le kit Starter.
Le bras pivote autour d'un axe parallèle à Y qui passe par (0, 0, PIVOT_Z), depuis une tour placée à +Y.
À 0° le téléphone est sur +X ; à 90° il est au-dessus.
"""

# Socle (boîtier sous la boîte, loge moteur et électronique)
SOCLE_X = 230.0
SOCLE_Y = 317.0
SOCLE_H = 50.0
WALL = 3.0

# Boîte 3 faces (format A4 x 210, comme les mires du kit Starter)
FLOOR_X = 210.0          # profondeur (axe caméra)
FLOOR_Y = 297.0          # largeur
PANEL_T = 3.0            # épaisseur des panneaux PVC
WALL_H = 210.0           # hauteur des murs arrière et côté
FLOOR_Z = SOCLE_H        # dessus du socle = dessous du plateau fixe
SQUARE = 30.0            # case ChArUco

# Roulement + plateau tournant (au centre du plateau fixe)
BEARING_H = 8.0
PLATTER_D = 200.0
PLATTER_T = 6.0
RING_D = 180.0           # couronne dentée GT2 sous le plateau
RING_T = 6.0
PLATTER_TOP_Z = FLOOR_Z + PANEL_T + 8.0   # plateau tournant 8 mm au-dessus du plateau fixe : 61

# Bras pivotant
PIVOT_ABOVE_PLATTER = 60.0
PIVOT_Z = PLATTER_TOP_Z + PIVOT_ABOVE_PLATTER     # 121
ARM_R = 300.0            # distance objectif - axe de pivot
ARM_PROFILE = 20.0       # profilé alu 20x20
ARM_PLANE_Y = FLOOR_Y / 2 + 22.0   # plan du bras, juste à l'extérieur de la boîte
COUNTER_L = 50.0         # bras de contrepoids (court pour ne pas toucher le socle à 90°)

# Tour de pivot (côté +Y, hors de la boîte)
TOWER_Y = ARM_PLANE_Y + 30.0
TOWER_W = 40.0
TOWER_D = 30.0

# Moteurs
NEMA = 42.3
NEMA_L = 40.0

# Téléphone, portrait (encombrement indicatif) : objectif en haut à 20 mm des bords
PHONE_W, PHONE_T, PHONE_H = 75.0, 8.0, 150.0
LENS_INSET = 20.0

# Pose d'affichage
ELEVATION_DEG = 30.0
