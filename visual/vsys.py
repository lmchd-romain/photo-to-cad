"""Système visuel du kit photo-to-cad : paramètres, mise en page et export SVG.

Une seule source de vérité : les fonctions de ce module produisent à la fois
  - le dessin vectoriel de chaque panneau (SVG en millimètres, PDF dérivé),
  - les coordonnées 3D exactes de chaque coin ChArUco et de chaque coin de marqueur
    (fichier kit_<taille>.json lu par la chaîne de mesure).

Repère boîte (mm, main droite) : origine au coin intérieur avant-gauche du plateau fixe,
X vers la droite le long du mur arrière, Y vers l'arrière, Z vers le haut.
Le mur arrière est en Y = D, le mur de côté en X = 0. La caméra est à l'avant (Y < 0).

Angle du plateau tournant θ : rotation autour de Z (sens trigonométrique vu de dessus)
du repère plateau par rapport au repère boîte. La lecture sur le cadran, en face de
l'index avant (direction -Y), vaut θ.
"""
from __future__ import annotations

import math
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

# --------------------------------------------------------------------------------------
# Couleurs (valeurs sRGB d'écran ; les valeurs CMJN d'impression sont dans la spec)
# --------------------------------------------------------------------------------------
BLACK = "#000000"          # K100 seul (pas de noir quadri : pas de défaut de repérage)
WHITE = "#FFFFFF"          # blanc du support (PVC mat non imprimé ou blanc de soulignement)
CHROMA = "#0072BC"         # « bleu de pose » : C100 M45 J0 N0, L*a*b* ≈ 47 / 2 / -50
CHROMA_LIGHT = "#4F9AD2"   # repère de centrage sur le bleu
INK_2 = "#5A5A5A"          # textes secondaires (K75)
INK_3 = "#9A9A9A"          # logo discret (K45)
CUT = "#FF00FF"            # calque de découpe « CutContour » (ton direct, non imprimé)

# Pastilles de calibration couleur : (nom, sRGB nominal, CMJN d'impression)
PATCHES = [
    ("W", "#FFFFFF", (0, 0, 0, 0)),
    ("N8", "#C6C6C6", (0, 0, 0, 25)),
    ("N6.5", "#9E9E9E", (0, 0, 0, 45)),
    ("N5", "#777777", (0, 0, 0, 62)),   # gris moyen ≈ 18 %
    ("N3.5", "#525252", (0, 0, 0, 78)),
    ("K", "#000000", (0, 0, 0, 100)),
    ("BLEU", CHROMA, (100, 45, 0, 0)),
    ("R", "#E2231A", (0, 100, 100, 0)),
    ("V", "#00A651", (100, 0, 100, 0)),
    ("B", "#2E3192", (100, 100, 0, 0)),
    ("C", "#00AEEF", (100, 0, 0, 0)),
    ("M", "#EC008C", (0, 100, 0, 0)),
    ("J", "#FFF200", (0, 0, 100, 0)),
    ("O", "#F7941D", (0, 50, 100, 0)),
]

# Dictionnaire maison : marqueurs 5x5 au format ArUco (même détecteur OpenCV, même robustesse),
# mais motifs propres générés à partir d'une graine secrète. Un détecteur ArUco ou AprilTag
# standard ne les décode pas. Le fichier .npy fait foi ; la graine sert seulement à le régénérer.
DICT_NAME = "P2C_5X5_750_v1"
DICT_FILE = Path(__file__).resolve().parent / "dictionnaire" / "p2c_5x5_750_v1.npy"
DICT_SEED = 20261129


def load_dictionary():
    if DICT_FILE.exists():
        d = cv2.aruco.Dictionary(np.load(DICT_FILE), 5, 2)
    else:
        d = cv2.aruco.extendDictionary(750, 5, randomSeed=DICT_SEED)
        DICT_FILE.parent.mkdir(exist_ok=True)
        np.save(DICT_FILE, d.bytesList)
    return d


DICTIONARY = load_dictionary()

# Code d'angle absolu : 72 secteurs de 5°, toute fenêtre de 7 secteurs consécutifs est unique
# (séquence cyclique, longueurs de plage ≤ 4, 34 secteurs noirs sur 72).
ANGLE_CODE = "001011000100001011110010100100010101110100111101101100110000110100011001"
CODE_WINDOW = 7
CODE_SECTOR_DEG = 5.0

INDEX_PHI = -90.0          # direction de l'index fixe (vers l'avant, côté utilisateur)


def _check_code():
    n = len(ANGLE_CODE)
    ext = ANGLE_CODE + ANGLE_CODE[:CODE_WINDOW - 1]
    wins = {ext[i:i + CODE_WINDOW] for i in range(n)}
    assert n * CODE_SECTOR_DEG == 360 and len(wins) == n, "code d'angle non unique"


_check_code()


# --------------------------------------------------------------------------------------
# Tailles
# --------------------------------------------------------------------------------------
@dataclass
class Size:
    name: str
    page: str
    W: float            # largeur intérieure (X), le long du mur arrière
    D: float            # profondeur intérieure (Y)
    H: float            # hauteur des murs (Z)
    platter_d: float    # diamètre du plateau tournant
    square: float       # case ChArUco
    marker: float       # marqueur ChArUco (murs)
    floor_square: float  # case ChArUco du plateau fixe (plus fine : seuls les coins sont libres)
    floor_marker: float
    id_base: int        # bloc de 250 identifiants
    gap: float          # jeu radial plateau / trou du plateau fixe
    ring_l: float = 12.0     # largeur de l'anneau gradué (zone mécanique)
    platter_h: float = 5.0   # dessus du plateau tournant au-dessus du dessus du plateau fixe
    margin: float = 10.0     # marge mini autour des damiers
    wall_top_reserve: float = 10.0   # haut des murs masqué par la lèvre des corniches d'éclairage
    puck_r: float = 14.0             # palets de spots rasants Ø 26 + 1 mm de garde
    serial: int = 0                  # numéro de série de l'exemplaire (imprimé sur le mur arrière)
    patch: float = 8.0       # côté des pastilles couleur
    n_ring_markers: int = 12
    extra: dict = field(default_factory=dict)

    @property
    def pucks(self):
        """Centres (repère boîte) des palets d'éclairage rasant posés dans les coins du plateau fixe.
        M : valeurs CAO du module lumière ; S et L : même retrait de 13 mm, provisoire."""
        return [(13.0, self.D - 13.0), (self.W - 13.0, self.D - 13.0), (13.0, 13.0)]

    @property
    def R(self):
        return self.platter_d / 2

    @property
    def k(self):            # facteur d'échelle par rapport à M
        return self.square / 30.0


SIZES = {
    "S": Size("S", "carré 160", 160, 160, 160, 100, 20, 15, 12, 9, 250, gap=3.0, ring_l=8.0, patch=6.0),
    "M": Size("M", "carré 240", 240, 240, 240, 160, 30, 22, 15, 11, 0, gap=3.0, ring_l=12.0, patch=8.0),
    "L": Size("L", "carré 360", 360, 360, 360, 250, 40, 30, 20, 15, 500, gap=3.0, ring_l=16.0, patch=12.0),
}

# Plages d'identifiants dans le bloc de chaque taille
ID_OFFSETS = {"plateau_fixe": 0, "arriere": 130, "cote": 170, "plateau_tournant": 210}
ID_BLOCK = 250


# --------------------------------------------------------------------------------------
# Primitives de dessin (coordonnées « feuille » : mm, x à droite, y vers le bas)
# --------------------------------------------------------------------------------------
class Sheet:
    def __init__(self, name, x0, y0, w, h, trim=None):
        self.name = name
        self.view = (x0, y0, w, h)       # zone de dessin
        self.trim = trim                 # contour de coupe (path d) ou None
        self.layers = {"fond": [], "motif": [], "texte": [], "decoupe": []}

    def add(self, layer, el):
        self.layers[layer].append(el)

    def rect(self, x, y, w, h, fill, layer="motif"):
        self.add(layer, f'<rect x="{x:.4f}" y="{y:.4f}" width="{w:.4f}" height="{h:.4f}" fill="{fill}"/>')

    def path(self, d, fill, layer="motif", extra=""):
        self.add(layer, f'<path d="{d}" fill="{fill}"{extra}/>')

    def line(self, x1, y1, x2, y2, w, color, layer="motif"):
        self.add(layer, f'<line x1="{x1:.4f}" y1="{y1:.4f}" x2="{x2:.4f}" y2="{y2:.4f}" '
                        f'stroke="{color}" stroke-width="{w:.3f}" stroke-linecap="butt"/>')

    def circle(self, cx, cy, r, fill="none", stroke=None, sw=0.1, layer="motif"):
        s = f' stroke="{stroke}" stroke-width="{sw:.3f}"' if stroke else ""
        self.add(layer, f'<circle cx="{cx:.4f}" cy="{cy:.4f}" r="{r:.4f}" fill="{fill}"{s}/>')

    def text(self, s, x, y, size, fill=BLACK, anchor="start", rot=0.0, weight="normal", layer="texte"):
        """Texte vectorisé (contours), sans dépendance de police à l'impression.
        (x, y) = point d'ancrage sur la ligne de base ; anchor = start | middle | end | center
        (center : centré aussi verticalement). rot en degrés (sens horaire, comme SVG)."""
        d, w, h = text_path(s, size, weight)
        dx = {"start": 0, "middle": -w / 2, "end": -w, "center": -w / 2}[anchor]
        dy = h / 2 if anchor == "center" else 0
        self.add(layer, f'<path transform="translate({x:.4f} {y:.4f}) rotate({rot:.4f}) '
                        f'translate({dx:.4f} {dy:.4f})" d="{d}" fill="{fill}"/>')
        return w

    def svg(self):
        x0, y0, w, h = self.view
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.3f}mm" height="{h:.3f}mm" '
               f'viewBox="{x0:.3f} {y0:.3f} {w:.3f} {h:.3f}">',
               f'<title>photo-to-cad · {self.name}</title>']
        for name, els in self.layers.items():
            if not els:
                continue
            attrs = ' fill="none" stroke="%s" stroke-width="0.1"' % CUT if name == "decoupe" else ""
            out.append(f'<g id="{name}"{attrs}>')
            out.extend(els)
            out.append("</g>")
        out.append("</svg>")
        return "\n".join(out)


_TP_CACHE = {}


def text_path(s, size, weight="normal"):
    """Contours du texte (DejaVu Sans) en path SVG, hauteur de capitale ≈ size mm."""
    key = (s, size, weight)
    if key in _TP_CACHE:
        return _TP_CACHE[key]
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath
    fp = FontProperties(family="DejaVu Sans", weight=weight)
    tp = TextPath((0, 0), s, size=size / 0.729, prop=fp)   # 0.729 = hauteur de capitale DejaVu
    verts, codes = tp.vertices, tp.codes
    parts = []
    i = 0
    while i < len(verts):
        c = codes[i]
        x, y = verts[i]
        if c == 1:
            parts.append(f"M{x:.3f} {-y:.3f}")
            i += 1
        elif c == 2:
            parts.append(f"L{x:.3f} {-y:.3f}")
            i += 1
        elif c == 3:
            (x1, y1), (x2, y2) = verts[i], verts[i + 1]
            parts.append(f"Q{x1:.3f} {-y1:.3f} {x2:.3f} {-y2:.3f}")
            i += 2
        elif c == 4:
            (x1, y1), (x2, y2), (x3, y3) = verts[i], verts[i + 1], verts[i + 2]
            parts.append(f"C{x1:.3f} {-y1:.3f} {x2:.3f} {-y2:.3f} {x3:.3f} {-y3:.3f}")
            i += 3
        elif c == 79:
            parts.append("Z")
            i += 1
        else:
            i += 1
    ext = tp.get_extents()
    res = (" ".join(parts), ext.x1, size)
    _TP_CACHE[key] = res
    return res


def marker_bits(mid):
    """Matrice 7x7 (bordure comprise), 1 = blanc."""
    return (DICTIONARY.generateImageMarker(int(mid), 7, borderBits=1) // 255).astype(int)


def marker_path(mid, size):
    """Path des modules noirs d'un marqueur centré sur l'origine (coordonnées image : y vers le bas)."""
    bits = marker_bits(mid)
    m = size / 7.0
    d = []
    for r in range(7):
        c = 0
        while c < 7:
            if bits[r, c] == 0:
                c1 = c
                while c1 < 7 and bits[r, c1] == 0:
                    c1 += 1
                x, y = -size / 2 + c * m, -size / 2 + r * m
                d.append(f"M{x:.4f} {y:.4f}h{(c1 - c) * m:.4f}v{m:.4f}h{-(c1 - c) * m:.4f}Z")
                c = c1
            else:
                c += 1
    return "".join(d)


def marker_corners_sheet(cx, cy, size, alpha_deg):
    """Coins (TL, TR, BR, BL dans l'ordre ArUco) d'un marqueur dessiné avec
    translate(cx cy) rotate(alpha), en coordonnées feuille."""
    a = math.radians(alpha_deg)
    ca, sa = math.cos(a), math.sin(a)
    h = size / 2
    out = []
    for lx, ly in [(-h, -h), (h, -h), (h, h), (-h, h)]:
        out.append((cx + ca * lx - sa * ly, cy + sa * lx + ca * ly))
    return out


def annular_sector(r0, r1, a0, a1):
    """Secteur d'anneau en coordonnées feuille centrées (angles en degrés, repère y vers le haut)."""
    def pt(r, a):
        return r * math.cos(math.radians(a)), -r * math.sin(math.radians(a))
    large = 1 if (a1 - a0) % 360 > 180 else 0
    p0, p1, p2, p3 = pt(r1, a0), pt(r1, a1), pt(r0, a1), pt(r0, a0)
    # dans la feuille (y vers le bas) un angle croissant tourne dans le sens anti-horaire : sweep=0
    return (f"M{p0[0]:.4f} {p0[1]:.4f}A{r1:.4f} {r1:.4f} 0 {large} 0 {p1[0]:.4f} {p1[1]:.4f}"
            f"L{p2[0]:.4f} {p2[1]:.4f}A{r0:.4f} {r0:.4f} 0 {large} 1 {p3[0]:.4f} {p3[1]:.4f}Z")


def polar(r, phi_deg, c=(0.0, 0.0)):
    """Point feuille (y vers le bas) pour un angle repère (y vers le haut)."""
    return c[0] + r * math.cos(math.radians(phi_deg)), c[1] - r * math.sin(math.radians(phi_deg))


def crop_marks(sh, w, h, off=3.0, ln=5.0):
    for (x, y, sx, sy) in [(0, 0, -1, -1), (w, 0, 1, -1), (0, h, -1, 1), (w, h, 1, 1)]:
        sh.line(x + sx * off, y, x + sx * (off + ln), y, 0.1, BLACK, "texte")
        sh.line(x, y + sy * off, x, y + sy * (off + ln), 0.1, BLACK, "texte")


def qc_cross(sh, x, y, s=4.0):
    sh.line(x - s / 2, y, x + s / 2, y, 0.15, BLACK)
    sh.line(x, y - s / 2, x, y + s / 2, 0.15, BLACK)
    sh.circle(x, y, s * 0.3, stroke=BLACK, sw=0.1)


def scale_bar(sh, x, y, length, k=1.0):
    sh.line(x, y, x + length, y, 0.2, BLACK)
    for i in range(int(length) + 1):
        if i % 10 == 0:
            hgt = 2.5 * k
        elif i % 5 == 0:
            hgt = 1.6 * k
        else:
            continue
        sh.line(x + i, y, x + i, y - hgt, 0.15, BLACK)
    sh.text(f"{int(length)} mm", x + length + 1.5, y, 1.6 * k, INK_2)


def badge(sh, x, y, size, letter):
    """Pastille de taille (logo discret) : carré arrondi gris + lettre."""
    r = size * 0.22
    sh.path(f"M{x + r:.3f} {y:.3f}h{size - 2 * r:.3f}a{r:.3f} {r:.3f} 0 0 1 {r:.3f} {r:.3f}"
            f"v{size - 2 * r:.3f}a{r:.3f} {r:.3f} 0 0 1 {-r:.3f} {r:.3f}h{-(size - 2 * r):.3f}"
            f"a{r:.3f} {r:.3f} 0 0 1 {-r:.3f} {-r:.3f}v{-(size - 2 * r):.3f}a{r:.3f} {r:.3f} 0 0 1 {r:.3f} {-r:.3f}Z",
            INK_3, "texte")
    sh.text(letter, x + size / 2, y + size / 2, size * 0.55, WHITE, "center", weight="bold")


SERIAL_START, SERIAL_STOP = "1101", "1011"


def serial_bits(serial):
    """24 bits de numéro de série + 8 bits de contrôle (CRC32 tronqué), encadrés."""
    data = f"{serial & 0xFFFFFF:024b}"
    crc = f"{zlib.crc32(serial.to_bytes(3, 'big')) & 0xFF:08b}"
    return SERIAL_START + data + crc + SERIAL_STOP


def decode_serial(bits):
    if len(bits) != 40 or bits[:4] != SERIAL_START or bits[-4:] != SERIAL_STOP:
        return None
    serial = int(bits[4:28], 2)
    return serial if serial_bits(serial) == bits else None


def serial_strip(sh, x, y, cell, serial, hgt=None):
    """Bande de numéro de série (40 cellules). (x, y) = coin haut-gauche. Renvoie les centres des cellules."""
    hgt = hgt or cell * 1.6
    centers = []
    for i, b in enumerate(serial_bits(serial)):
        if b == "1":
            sh.rect(x + i * cell, y, cell, hgt, BLACK)
        centers.append((x + (i + 0.5) * cell, y + hgt / 2))
    return centers


def wordmark(sh, x, y, k, sz):
    w = sh.text("photo-to-cad", x, y, 2.2 * k, INK_3, weight="bold")
    sh.text(f"kit {sz.name} · système visuel v1", x + w + 1.5 * k, y, 1.6 * k, INK_3)


# --------------------------------------------------------------------------------------
# Damiers ChArUco (plateau fixe, murs)
# --------------------------------------------------------------------------------------
def face_square(sz, face):
    return (sz.floor_square, sz.floor_marker) if face == "plateau_fixe" else (sz.square, sz.marker)


def charuco(sz, face, nx, ny):
    first = sz.id_base + ID_OFFSETS[face]
    n = (nx * ny) // 2
    ids = np.arange(first, first + n, dtype=np.int32)
    sq, mk = face_square(sz, face)
    b = cv2.aruco.CharucoBoard((nx, ny), sq, mk, DICTIONARY, ids)
    b.setLegacyPattern(False)
    return b, ids


def draw_charuco(sh, sz, board, ids, ox, oy, keep_square):
    """Dessine le damier à (ox, oy). keep_square(x, y, s) -> False pour laisser une case vide.
    Renvoie les identifiants dessinés, les coins valides et les coins des marqueurs (feuille)."""
    nx, ny = board.getChessboardSize()
    s = board.getSquareLength()
    mlen = board.getMarkerLength()
    objp = np.array(board.getObjPoints())          # (n, 4, 3) coordonnées damier (y vers le bas)
    drawn_ids = []
    mk_sheet = {}
    kept = np.zeros((ny, nx), bool)
    for j in range(ny):
        for i in range(nx):
            kept[j, i] = keep_square(ox + i * s, oy + j * s, s)
            if kept[j, i] and (i + j) % 2 == 0:
                sh.rect(ox + i * s, oy + j * s, s, s, BLACK)
    for mid, quad in zip(ids, objp):
        cx, cy = quad[:, 0].mean(), quad[:, 1].mean()
        i, j = int(cx // s), int(cy // s)
        if not kept[j, i]:
            continue
        drawn_ids.append(int(mid))
        mk_sheet[int(mid)] = [(ox + float(q[0]), oy + float(q[1])) for q in quad]
        sh.add("motif", f'<path transform="translate({ox + cx:.4f} {oy + cy:.4f})" '
                        f'd="{marker_path(mid, mlen)}" fill="{BLACK}"/>')
    # coin intérieur (i, j) valide si ses 4 cases voisines sont dessinées
    valid = []
    for j in range(1, ny):
        for i in range(1, nx):
            if kept[j - 1, i - 1] and kept[j - 1, i] and kept[j, i - 1] and kept[j, i]:
                valid.append((j - 1) * (nx - 1) + (i - 1))
    return drawn_ids, valid, mk_sheet


def grid_dims(sz, w, h, sq=None):
    sq = sq or sz.square
    nx = int((w - 2 * sz.margin * sz.k) // sq)
    ny = int((h - 2 * sz.margin * sz.k) // sq)
    return nx, ny


# --------------------------------------------------------------------------------------
# Panneaux
# --------------------------------------------------------------------------------------
PAD = 12.0   # marge autour de la coupe (repères de coupe, légendes)


def floor_sheet(sz):
    """Plateau fixe (dessous de la boîte), vu de dessus, avant de la boîte en bas de la feuille."""
    W, D, k, R = sz.W, sz.D, sz.k, sz.R
    sh = Sheet(f"plateau fixe {sz.name}", -PAD, -PAD, W + 2 * PAD, D + 2 * PAD)
    c = (W / 2, D / 2)
    fsq = sz.floor_square
    nx, ny = grid_dims(sz, W, D, fsq)
    # la bande avant (pastilles, logo) prend 2 rangées de pastilles + marges
    strip = 2 * sz.patch + 0.6 * k + 2 * 2.0 * k
    while sz.margin * k + ny * fsq > D - strip:
        ny -= 1
    ox = (W - nx * fsq) / 2
    oy = sz.margin * k                                  # damier calé côté mur arrière
    r_hole = R + sz.gap                                 # trou (jeu radial à confirmer par la mécanique)
    r_band = R + 3.0                                    # bande fixe réservée : R+3 à R+3+l
    r_excl = r_band + sz.ring_l + 0.5

    pucks_sheet = [(px_, D - py_) for px_, py_ in sz.pucks]

    def keep(x, y, s):
        def dist(cx_, cy_):
            return math.hypot(min(max(cx_, x), x + s) - cx_, min(max(cy_, y), y + s) - cy_)
        return dist(*c) > r_excl and all(dist(*pp) > sz.puck_r for pp in pucks_sheet)

    # Constellation de marqueurs : une cellule sur la grille de pas fsq reçoit un marqueur si sa tuile
    # (marqueur + 1 module de marge blanche) ne touche ni la bande fixe, ni un palet, ni la bande avant.
    # Plus dense qu'un damier dans les coins étroits laissés par le trou du plateau tournant.
    mf = sz.floor_marker
    mks, drawn = {}, []
    nid = sz.id_base + ID_OFFSETS["plateau_fixe"]
    for j in range(ny):
        for i in range(nx):
            x, y = ox + i * fsq, oy + j * fsq
            if not keep(x, y, fsq):
                continue
            cx_, cy_ = x + fsq / 2, y + fsq / 2
            sh.add("motif", f'<path transform="translate({cx_:.4f} {cy_:.4f})" d="{marker_path(nid, mf)}" '
                            f'fill="{BLACK}"/>')
            mks[nid] = marker_corners_sheet(cx_, cy_, mf, 0.0)
            drawn.append(nid)
            nid += 1

    # Vernier (lecture au 1/10 de degré) devant l'index avant, et index aux 4 points cardinaux
    r0 = r_band + 0.3
    lb = sz.ring_l
    tw = 0.15 if R < 60 else 0.2
    for kk in range(11):
        phi = INDEX_PHI - 0.9 * kk          # sens des valeurs croissantes du cadran
        L = (0.45 if kk in (0, 10) else 0.34 if kk == 5 else 0.24) * lb
        sh.line(*polar(r0, phi, c), *polar(r0 + L, phi, c), tw * (2 if kk == 0 else 1), BLACK)
        if kk in (5, 10):
            sh.text(str(kk), *polar(r0 + L + 0.12 * lb + 0.6, phi, c), max(1.4, 0.15 * lb), INK_2, "center",
                    rot=-(phi + 90))

    def tri(phi, r_tip, a):
        dphi = math.degrees(a / r_tip)
        p0, p1, p2 = polar(r_tip, phi, c), polar(r_tip + 1.6 * a, phi - dphi, c), polar(r_tip + 1.6 * a, phi + dphi, c)
        sh.path(f"M{p0[0]:.3f} {p0[1]:.3f}L{p1[0]:.3f} {p1[1]:.3f}L{p2[0]:.3f} {p2[1]:.3f}Z", BLACK)

    a = 0.12 * lb
    tri(INDEX_PHI, r0 + 0.45 * lb + 0.3, a)              # index principal, au bout du trait 0 du vernier
    for phi in (0, 90, 180):
        tri(phi, r0, a)
        sh.line(*polar(r0, phi, c), *polar(r0 + 0.45 * lb, phi, c), tw, BLACK)
    # graduations fixes tous les 10° (lecture grossière depuis n'importe quel côté)
    for v in range(0, 360, 10):
        phi = INDEX_PHI - v
        if v in (90, 180, 270) or v <= 20 or v >= 340:     # pas de trait fixe près du vernier
            continue
        sh.line(*polar(r0, phi, c), *polar(r0 + 0.18 * lb, phi, c), tw, INK_2)

    # Bande avant : pastilles couleur (2 rangées de 7), logo, règle, croix de contrôle
    p, g = sz.patch, 0.6 * k
    front_top = oy + ny * fsq                            # bas du damier
    strip_h = D - front_top
    py = front_top + (strip_h - (2 * p + g)) / 2
    px = max(ox, 13.0 + sz.puck_r + 1.0)                 # à droite du palet avant-gauche
    for pp in pucks_sheet:                                # emplacement des palets : cercle gris fin
        sh.add("texte", f'<circle cx="{pp[0]:.3f}" cy="{pp[1]:.3f}" r="13" fill="none" stroke="{INK_3}" '
                        f'stroke-width="0.15" stroke-dasharray="1 1"/>')
    patches = []
    for n, (name, col, _) in enumerate(PATCHES):
        rr, cc = divmod(n, 7)
        x, y = px + cc * (p + g), py + rr * (p + g)
        sh.rect(x, y, p, p, col)
        if name == "W":
            sh.add("motif", f'<rect x="{x:.3f}" y="{y:.3f}" width="{p:.3f}" height="{p:.3f}" '
                            f'fill="none" stroke="{INK_3}" stroke-width="0.1"/>')
        patches.append({"name": name, "srgb": col, "center_box_mm": [x + p / 2, D - (y + p / 2), 0.0],
                        "size_mm": p})
    ex = W - ox
    base = py + p + g / 2 + 0.6 * k
    wm_w = text_path("photo-to-cad", 2.2 * k, "bold")[1] + 1.5 * k + \
        text_path(f"kit {sz.name} · système visuel v1", 1.6 * k)[1]
    bsz = 2 * p + g
    badge(sh, ex - bsz, py, bsz, sz.name)
    wordmark(sh, ex - bsz - 2 * k - wm_w, py + 2.4 * k, k, sz)
    sb = 50.0 if sz.name == "S" else 100.0
    scale_bar(sh, ex - bsz - 2 * k - sb - 8 * k, py + 2 * p + g, sb, k)
    sh.text("PLATEAU FIXE · imprimer à 100 % · PVC mat", ex - bsz - 2 * k - wm_w, py + 2.4 * k + 3.0 * k,
            1.4 * k, INK_2)
    # croix de contrôle de cote, dans la marge arrière (distance nominale gravée)
    qy = oy / 2
    qx0, qx1 = 30.0, W - 30.0                            # entre les palets d'éclairage des coins arrière
    qc_cross(sh, qx0, qy, 3 * k)
    qc_cross(sh, qx1, qy, 3 * k)
    sh.text(f"{qx1 - qx0:.0f} mm", qx0 + 3 * k, qy + 0.6 * k, 1.4 * k, INK_2)
    # bande de numéro de série, centrée dans la marge arrière (visible des vues plongeantes)
    # décalée à droite du centre : l'objet posé au centre ne la masque pas en vue de face
    cell = 1.8 * k
    ser_centers = serial_strip(sh, qx1 - 4 * k - 40 * cell, qy - 1.5 * k, cell, sz.serial, 3.0 * k)

    crop_marks(sh, W, D)
    sh.add("decoupe", f'<rect x="0" y="0" width="{W}" height="{D}"/>')
    sh.add("decoupe", f'<circle cx="{c[0]}" cy="{c[1]}" r="{r_hole}"/>')

    # 3D : feuille (x, y) -> boîte (x, D - y, 0)
    meta = {"face": "plateau_fixe", "type": "constellation", "pitch_mm": fsq, "marker_mm": mf,
            "origin_sheet_mm": [ox, oy], "ids": [drawn[0], drawn[-1]], "drawn_ids": drawn,
            "markers_box_mm": {m: [[x, D - y, 0.0] for x, y in q] for m, q in mks.items()},
            "hole_d_mm": 2 * r_hole, "fixed_band_mm": [r_band, r_band + sz.ring_l], "patches": patches,
            "qc_mm": qx1 - qx0, "sheet_to_box": "X = x ; Y = D - y ; Z = 0",
            "serial": {"value": sz.serial, "cells_box_mm": [[x, D - y, 0.0] for x, y in ser_centers],
                       "cell_mm": cell, "format": "1101 + 24 bits série + 8 bits CRC32 & 0xFF + 1011, noir = 1"}}
    return sh, meta


def axis(sh, x, y, L, k, labels):
    sh.line(x, y, x + L, y, 0.2, INK_2)
    sh.line(x, y, x, y - L, 0.2, INK_2)
    a = 0.8 * k
    sh.path(f"M{x + L + a:.3f} {y:.3f}l{-1.6 * a:.3f} {-a * 0.7:.3f}v{1.4 * a:.3f}Z", INK_2)
    sh.path(f"M{x:.3f} {y - L - a:.3f}l{-a * 0.7:.3f} {1.6 * a:.3f}h{1.4 * a:.3f}Z", INK_2)
    sh.text(labels[0], x + L + 1.2 * a, y + 0.6 * k, 1.5 * k, INK_2)
    sh.text(labels[1], x + 0.8 * k, y - L, 1.5 * k, INK_2)


def wall_sheet(sz, face):
    """Mur arrière (vu de l'avant) ou mur de côté gauche (vu de l'intérieur)."""
    k = sz.k
    w = sz.W if face == "arriere" else sz.D
    h = sz.H
    sh = Sheet(f"{face} {sz.name}", -PAD, -PAD, w + 2 * PAD, h + 2 * PAD)
    nx, ny = grid_dims(sz, w, h)
    top = sz.wall_top_reserve                           # bande masquée par la corniche : rien d'utile
    oy = top + 6 * k
    while oy + ny * sz.square > h - 8 * k:
        ny -= 1
    ox = (w - nx * sz.square) / 2
    board, ids = charuco(sz, face, nx, ny)
    drawn, valid, mks = draw_charuco(sh, sz, board, ids, ox, oy, lambda *a: True)
    # règle de hauteur (Z) dans la marge gauche, depuis le pied du mur
    rx = ox * 0.45
    for zmm in range(0, int(h) + 1):
        if zmm % 5:
            continue
        L = (2.2 if zmm % 50 == 0 else 1.5 if zmm % 10 == 0 else 0.9) * k
        y = h - zmm
        sh.line(rx, y, rx + L, y, 0.12, INK_2)
        if zmm % 50 == 0 and 0 < zmm < h - top - 3:
            sh.text(str(zmm), rx - 0.4 * k, y - 0.6 * k, 1.2 * k, INK_2, "end", rot=-90)
    # limite de la zone masquée par la corniche
    sh.add("texte", f'<line x1="0" y1="{top:.3f}" x2="{w:.3f}" y2="{top:.3f}" stroke="{INK_3}" '
                    f'stroke-width="0.12" stroke-dasharray="2 1.5"/>')
    sh.text("zone masquée par la corniche d'éclairage", w / 2, top - 1.5, 1.2 * k, INK_3, "middle")
    # bandeau haut : nom de face, plages d'ID, logo ; bandeau bas : croix de contrôle
    ty = top + 4 * k
    label = "MUR ARRIÈRE" if face == "arriere" else "MUR DE CÔTÉ (gauche)"
    serial_centers = None
    sh.text(f"{label} · n° {sz.serial:06d}" if face == "arriere" else label, ox, ty, 1.5 * k, INK_2)
    bsz = 4.5 * k
    badge(sh, w - ox - bsz, ty - bsz * 0.78, bsz, sz.name)
    wm_w = text_path("photo-to-cad", 2.2 * k, "bold")[1] + 1.5 * k + \
        text_path(f"kit {sz.name} · système visuel v1", 1.6 * k)[1]
    wordmark(sh, w - ox - bsz - 2 * k - wm_w, ty, k, sz)
    qy = (oy + ny * sz.square + h) / 2
    qc_cross(sh, ox, qy, 3 * k)
    qc_cross(sh, w - ox, qy, 3 * k)
    sh.text(f"{w - 2 * ox:.0f} mm", ox + 3 * k, qy + 0.6 * k, 1.4 * k, INK_2)
    if face == "arriere":        # bande du numéro de série en pied de mur (visible des vues rasantes)
        # décalée à gauche (l'objet masque le centre du mur en vue de face)
        serial_centers = serial_strip(sh, ox + 12 * k, qy - 1.5 * k, 1.6 * k, sz.serial, 3.0 * k)
    axis(sh, w - 9 * k if face == "cote" else 3 * k, h - 3 * k, 6 * k, k,
         ("Y", "Z") if face == "cote" else ("X", "Z"))
    crop_marks(sh, w, h)
    sh.add("decoupe", f'<rect x="0" y="0" width="{w}" height="{h}"/>')
    chess = board.getChessboardCorners()
    if face == "arriere":
        to3 = lambda x, y: [x, sz.D, h - y]
        rule = "X = x ; Y = D ; Z = H - y"
    else:
        to3 = lambda x, y: [0.0, x, h - y]
        rule = "X = 0 ; Y = x ; Z = H - y"
    corners3d = {int(i): to3(ox + chess[i][0], oy + chess[i][1]) for i in valid}
    meta = {"face": face, "nx": nx, "ny": ny, "origin_sheet_mm": [ox, oy], "ids": [int(ids[0]), int(ids[-1])],
            "drawn_ids": drawn, "valid_corners": valid, "corners_box_mm": corners3d,
            "markers_box_mm": {m: [to3(x, y) for x, y in q] for m, q in mks.items()},
            "qc_mm": w - 2 * ox, "sheet_to_box": rule}
    if serial_centers:
        meta["serial"] = {"value": sz.serial, "cells_box_mm": [to3(x, y) for x, y in serial_centers],
                          "cell_mm": 1.6 * k, "format": "1101 + 24 bits série + 8 bits CRC32 & 0xFF + 1011, noir = 1"}
    return sh, meta


def ring_bands(sz):
    """Bandes radiales de l'anneau gradué (zone mécanique : R-2-l à R-2)."""
    l = sz.ring_l
    ro = sz.R - 2.0
    ri = ro - l
    nh = max(1.5, 0.2 * l)
    t10 = 0.30 * l
    rn = ro - 0.4 - t10 - 0.3 - nh / 2
    return {"r_out": ro, "r_in": ri, "tick_1": 0.16 * l, "tick_5": 0.24 * l, "tick_10": t10,
            "tick_r": ro - 0.4, "num_r": rn, "num_h": nh,
            "code_r0": ri + 0.4, "code_r1": rn - nh / 2 - 0.45}


def disk_layout(sz):
    rd = sz.R - 2.0 - sz.ring_l
    m = 0.19 * sz.R
    t = m * 9 / 7
    rm = math.sqrt((rd - 0.8) ** 2 - (t / 2) ** 2) - t / 2
    return {"r": rd, "marker": m, "tile": t, "marker_r": rm}


def _platter_view(sz):
    R = sz.R
    return (-R - PAD, -R - PAD, 2 * R + 2 * PAD, 2 * R + 2 * PAD)


def ring_sheet(sz):
    """Anneau gradué et codé (étiquette annulaire). Feuille centrée sur l'axe ;
    0 du cadran vers l'avant quand θ = 0."""
    k = sz.k
    b = ring_bands(sz)
    sh = Sheet(f"anneau {sz.name}", *_platter_view(sz))
    ro, ri = b["r_out"], b["r_in"]
    sh.path(f"M{ro} 0A{ro} {ro} 0 1 0 {-ro} 0A{ro} {ro} 0 1 0 {ro} 0Z"
            f"M{ri} 0A{ri} {ri} 0 1 1 {-ri} 0A{ri} {ri} 0 1 1 {ri} 0Z", WHITE, "fond",
            extra=' fill-rule="evenodd"')
    code = ANGLE_CODE
    s = 0
    while s < len(code):
        if code[s] == "1":
            e = s
            while e < len(code) and code[e] == "1":
                e += 1
            a_hi = INDEX_PHI - CODE_SECTOR_DEG * s     # valeur v -> angle plateau INDEX_PHI - v
            a_lo = INDEX_PHI - CODE_SECTOR_DEG * e
            sh.path(annular_sector(b["code_r0"], b["code_r1"], a_lo, a_hi), BLACK)
            s = e
        else:
            s += 1
    tw = 0.18 if sz.R < 60 else 0.22 if sz.R < 100 else 0.28
    for v in range(360):
        phi = INDEX_PHI - v
        L = b["tick_10"] if v % 10 == 0 else b["tick_5"] if v % 5 == 0 else b["tick_1"]
        sh.line(*polar(b["tick_r"], phi), *polar(b["tick_r"] - L, phi), tw * (1.6 if v % 10 == 0 else 1), BLACK)
        if v % 10 == 0:
            bold = v % 90 == 0
            sh.text(str(v), *polar(b["num_r"], phi), b["num_h"], BLACK, "center",
                    rot=-(phi + 90), weight="bold" if bold else "normal")
    sh.add("decoupe", f'<circle cx="0" cy="0" r="{ro}"/>')
    sh.add("decoupe", f'<circle cx="0" cy="0" r="{ri}"/>')
    meta = {"r_out_mm": ro, "r_in_mm": ri, "bands_mm": b, "angle_code": code,
            "code_sector_deg": CODE_SECTOR_DEG, "code_window": CODE_WINDOW, "index_phi_deg": INDEX_PHI,
            "dial": "valeur v dessinée à l'angle plateau φ = index_phi - v ; la valeur lue en face de l'index fixe vaut θ",
            "code_rule": "secteur s (valeurs [5s, 5s+5[) noir si angle_code[s] = '1'"}
    return sh, meta


DISKS = {"bleu": (CHROMA, "#4F9AD2", 0), "vert": ("#00A651", "#5BC48A", 12)}


def disk_sheet(sz, variant="bleu"):
    """Disque de mire amovible : fond de segmentation + 12 marqueurs ArUco."""
    col, light, id_off = DISKS[variant]
    d = disk_layout(sz)
    sh = Sheet(f"disque {variant} {sz.name}", *_platter_view(sz))
    rd = d["r"]
    sh.circle(0, 0, rd, fill=col, layer="fond")
    cr = 0.05 * sz.R
    sh.line(-cr, 0, cr, 0, 0.25, light)
    sh.line(0, -cr, 0, cr, 0.25, light)
    for rr in (0.2 * sz.R, 0.4 * sz.R):
        sh.circle(0, 0, rr, stroke=light, sw=0.2)
    # détrompeur visuel : triangle clair au 0 du cadran
    a = 0.035 * sz.R
    tip = polar(rd - 2.2 * a, INDEX_PHI)
    p1, p2 = polar(rd - 0.6, INDEX_PHI - a / rd * 57.3), polar(rd - 0.6, INDEX_PHI + a / rd * 57.3)
    sh.path(f"M{tip[0]:.3f} {tip[1]:.3f}L{p1[0]:.3f} {p1[1]:.3f}L{p2[0]:.3f} {p2[1]:.3f}Z", light)
    ring = []
    m, t = d["marker"], d["tile"]
    for n in range(sz.n_ring_markers):
        phi = 15.0 + 360.0 * n / sz.n_ring_markers      # décalé de 15° : le 0 reste libre (détrompeur)
        mid = sz.id_base + ID_OFFSETS["plateau_tournant"] + id_off + n
        cx, cy = polar(d["marker_r"], phi)
        alpha = 90.0 - phi                  # haut du marqueur vers l'extérieur
        sh.add("motif", f'<rect transform="translate({cx:.4f} {cy:.4f}) rotate({alpha:.4f})" '
                        f'x="{-t / 2:.4f}" y="{-t / 2:.4f}" width="{t:.4f}" height="{t:.4f}" fill="{WHITE}"/>')
        sh.add("motif", f'<path transform="translate({cx:.4f} {cy:.4f}) rotate({alpha:.4f})" '
                        f'd="{marker_path(mid, m)}" fill="{BLACK}"/>')
        cs = marker_corners_sheet(cx, cy, m, alpha)
        ring.append({"id": int(mid), "phi_deg": phi, "corners_platter_mm": [[x, -y, 0.0] for x, y in cs]})
    sh.text(f"photo-to-cad · {sz.name} · disque {variant}", 0, 0.30 * sz.R, max(1.5, 0.032 * sz.R), light,
            "middle")
    sh.add("decoupe", f'<circle cx="0" cy="0" r="{rd}"/>')
    meta = {"variant": variant, "srgb": col, "r_mm": rd, "marker_mm": m, "marker_r_mm": d["marker_r"],
            "ids": [ring[0]["id"], ring[-1]["id"]], "markers": ring}
    return sh, meta


def build(sz):
    floor, mf = floor_sheet(sz)
    back, mb = wall_sheet(sz, "arriere")
    side, ms = wall_sheet(sz, "cote")
    ring, mr = ring_sheet(sz)
    sheets = {"plateau_fixe": floor, "arriere": back, "cote": side, "anneau": ring}
    disks = {}
    for v in DISKS:
        sh, md = disk_sheet(sz, v)
        sheets[f"disque_{v}"] = sh
        disks[v] = md
    kit = {
        "schema": "photo-to-cad/kit@1", "size": sz.name, "page": sz.page, "units": "mm",
        "dictionary": DICT_NAME, "dictionary_file": "dictionnaire/p2c_5x5_750_v1.npy",
        "legacy_pattern": False, "serial": sz.serial,
        "box_inner_mm": [sz.W, sz.D, sz.H],
        "frame": "origine coin intérieur avant-gauche du plateau fixe ; X droite (le long du mur arrière), "
                 "Y vers l'arrière, Z haut. Caméra à l'avant (Y < 0).",
        "square_mm": sz.square, "marker_mm": sz.marker,
        "floor_square_mm": sz.floor_square, "floor_marker_mm": sz.floor_marker,
        "id_block": [sz.id_base, sz.id_base + ID_BLOCK - 1],
        "id_ranges": {"plateau_fixe": [sz.id_base, sz.id_base + 129], "arriere": [sz.id_base + 130, sz.id_base + 169],
                      "cote": [sz.id_base + 170, sz.id_base + 209],
                      "disque_bleu": [sz.id_base + 210, sz.id_base + 221],
                      "disque_vert": [sz.id_base + 222, sz.id_base + 233],
                      "reserve": [sz.id_base + 234, sz.id_base + ID_BLOCK - 1]},
        "boards": {"plateau_fixe": mf, "arriere": mb, "cote": ms},
        "plateau_tournant": {"diameter_mm": 2 * sz.R, "top_above_floor_mm": sz.platter_h,
                             "center_box_mm": [sz.W / 2, sz.D / 2, sz.platter_h],
                             "frame": "p = x feuille ; q = -y feuille ; point boîte = centre + Rz(θ)·(p, q, 0)",
                             "anneau": mr, "disques": disks},
        "colors": {"patches": mf["patches"],
                   "note": "valeurs sRGB nominales ; remplacer par les L*a*b* mesurés du lot d'impression"},
    }
    return sheets, kit
