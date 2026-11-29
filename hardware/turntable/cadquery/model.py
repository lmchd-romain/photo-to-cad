"""Modèle CadQuery du prototype MVP du scanner à plateau tournant.

Usage : python cadquery/model.py [--taille S|M|L|toutes] [--elevation 30] [--accessoire magsafe|pince]
Produit step/<taille>/*.step (une pièce par fichier + assemblage). Les STEP s'importent dans Fusion 360.
Rendus : python cadquery/render_vtk.py
"""
import argparse
import os
import sys

import cadquery as cq

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import params as P  # noqa: E402


# ---------- primitives ----------
def box(sx, sy, sz, cx, cy, cz):
    return cq.Workplane("XY").box(sx, sy, sz).translate((cx, cy, cz))


def box_span(x0, x1, y0, y1, z0, z1):
    return box(abs(x1 - x0), abs(y1 - y0), abs(z1 - z0), (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)


def zcyl(d, z0, h, x=0.0, y=0.0):
    return cq.Workplane("XY").add(cq.Solid.makeCylinder(d / 2, h, cq.Vector(x, y, z0), cq.Vector(0, 0, 1)))


def ycyl(d, y0, h, x, z):
    return cq.Workplane("XY").add(cq.Solid.makeCylinder(d / 2, h, cq.Vector(x, y0, z), cq.Vector(0, 1, 0)))


def xcyl(d, x0, h, y, z):
    return cq.Workplane("XY").add(cq.Solid.makeCylinder(d / 2, h, cq.Vector(x0, y, z), cq.Vector(1, 0, 0)))


def union_all(shapes):
    out = shapes[0]
    for s in shapes[1:]:
        out = out.union(s)
    return out


# ---------- cotes dérivées (recalculées à chaque changement de taille) ----------
def set_size(size):
    global X_BACK, Y_SIDE, FLOOR_TOP, HOLE_D
    global PH_X0, PH_ZHI, PH_ZLO, PH_YHI, PH_YLO, PH_YC, PH_ZC, ATTACH_X, PLATE_X0, PLATE_X1, BAR_X, Z_LOW
    P.select(size)
    X_BACK = -P.FLOOR_X / 2          # face avant du mur arrière
    Y_SIDE = -P.FLOOR_Y / 2          # face intérieure du mur de côté
    FLOOR_TOP = P.FLOOR_Z + P.PANEL_T
    HOLE_D = P.PLATTER_D + 2 * P.HOLE_CLEAR
    # Téléphone à 0°, en paysage (objectif sur l'axe, en (ARM_R, 0, PIVOT_Z), dos vers l'objet).
    # Le portrait ferait descendre le téléphone sous le sol à 0°.
    PH_X0 = P.ARM_R
    PH_ZHI = P.PIVOT_Z + P.LENS_INSET
    PH_ZLO = PH_ZHI - P.PHONE_W
    PH_YHI = P.LENS_INSET            # l'objectif est près du bout +Y (côté bras)
    PH_YLO = PH_YHI - P.PHONE_H
    PH_YC = (PH_YLO + PH_YHI) / 2
    PH_ZC = (PH_ZLO + PH_ZHI) / 2
    ATTACH_X = PH_X0 - 6             # face avant de l'accessoire
    PLATE_X0, PLATE_X1 = ATTACH_X - 6, ATTACH_X   # attache rapide commune
    BAR_X = PLATE_X0 - P.ARM_PROFILE / 2
    Z_LOW = PH_ZLO - 25              # traverse basse, sous le téléphone


set_size("M")


# ---------- base : socle, boîte 3 faces et plateaux ----------
MAST_INSERT_D = 5.6   # logement insert laiton M4 à chaud
MAST_INSERT_L = 8.0


def socle():
    outer = box(P.SOCLE_X, P.SOCLE_Y, P.SOCLE_H, 0, 0, P.SOCLE_H / 2)
    pocket = box(P.SOCLE_X - 2 * P.WALL, P.SOCLE_Y - 2 * P.WALL, P.SOCLE_H - 2 * P.WALL, 0, 0, P.SOCLE_H / 2)
    body = outer.cut(pocket).cut(zcyl(HOLE_D, P.SOCLE_H - P.WALL - 1, P.WALL + 2))
    # Coin avant droit (+X, +Y) : bossage plein pour le mât du module lumière
    # (mât Ø 10 à 5 mm des faces), deux inserts M4 verticaux dans la marge hors boîte.
    cx, cy = P.SOCLE_X / 2 - 5, P.SOCLE_Y / 2 - 5
    boss = box_span(cx - 17, P.SOCLE_X / 2, cy - 17, P.SOCLE_Y / 2, 0, P.SOCLE_H)
    body = body.union(boss)
    for x, y in ((cx - 10, cy), (cx, cy - 10)):
        body = body.cut(zcyl(MAST_INSERT_D, P.SOCLE_H - MAST_INSERT_L, MAST_INSERT_L + 1, x, y))
    return body


def interface_rail():
    """Partie fixe de l'interface du module bras, sur la face +Y du socle :
    rail en queue d'aronde, deux goupilles de centrage, connecteur 4 contacts au centre."""
    zc = P.SOCLE_H / 2
    y0, y1 = P.RAIL_Y, P.RAIL_Y + P.RAIL_T
    rail = (cq.Workplane("XZ").workplane(offset=-y0)
            .polyline([(-P.RAIL_W / 2 + 6, zc - P.RAIL_H / 2), (P.RAIL_W / 2 - 6, zc - P.RAIL_H / 2),
                       (P.RAIL_W / 2, zc + P.RAIL_H / 2), (-P.RAIL_W / 2, zc + P.RAIL_H / 2)]).close()
            .extrude(-P.RAIL_T))
    pins = [ycyl(6, y1, 6, x, zc) for x in (-P.RAIL_W / 2 + 12, P.RAIL_W / 2 - 12)]
    return union_all([rail] + pins)


def connecteur():
    zc = P.SOCLE_H / 2
    return box_span(-8, 8, P.RAIL_Y + P.RAIL_T, P.RAIL_Y + P.RAIL_T + 2, zc - 5, zc + 5)


def plateau_fixe():
    """Dessous de la boîte : le plateau fixe, percé au centre pour le plateau tournant."""
    plate = box_span(X_BACK, -X_BACK, Y_SIDE, -Y_SIDE, P.FLOOR_Z, FLOOR_TOP)
    return plate.cut(zcyl(HOLE_D, P.FLOOR_Z - 1, P.PANEL_T + 2))


def anneau_fixe():
    """Bande de référence fixe autour du trou (R+3 .. R+3+l), réservée au système visuel."""
    r0 = HOLE_D / 2
    return zcyl(2 * (r0 + P.RING_W), FLOOR_TOP, 0.4).cut(zcyl(2 * r0, FLOOR_TOP - 1, 2))


def mur_arriere():
    return box_span(X_BACK - P.PANEL_T, X_BACK, Y_SIDE - P.PANEL_T, -Y_SIDE, P.FLOOR_Z, FLOOR_TOP + P.WALL_H)


def mur_cote():
    return box_span(X_BACK, -X_BACK, Y_SIDE - P.PANEL_T, Y_SIDE, P.FLOOR_Z, FLOOR_TOP + P.WALL_H)


def _cells(n_u, n_v, u_len, v_len):
    """Centres des cases noires d'un damier centré (u, v dans le plan du panneau)."""
    s = P.SQUARE
    u0 = -n_u * s / 2 + s / 2
    v0 = -n_v * s / 2 + s / 2
    for i in range(n_u):
        for j in range(n_v):
            if (i + j) % 2 == 0:
                yield u0 + i * s, v0 + j * s


def damier_plateau_fixe():
    s, t = P.SQUARE - 0.5, 0.4
    cells = []
    for u, v in _cells(int(P.FLOOR_X // P.SQUARE), int(P.FLOOR_Y // P.SQUARE), 0, 0):
        # on garde les cases entièrement hors du trou central
        far = min((abs(u) - s / 2) ** 2 + (abs(v) - s / 2) ** 2, 1e9) ** 0.5
        if far > HOLE_D / 2 + P.RING_W + 1:
            cells.append(box(s, s, t, u, v, FLOOR_TOP + t / 2))
    return union_all(cells)


def damier_mur_arriere():
    s, t = P.SQUARE - 0.5, 0.4
    zc = FLOOR_TOP + P.WALL_H / 2
    cells = [box(t, s, s, X_BACK + t / 2, v, zc + w) for v, w in _cells(int(P.FLOOR_Y // P.SQUARE), int(P.WALL_H // P.SQUARE), 0, 0)]
    return union_all(cells)


def damier_mur_cote():
    s, t = P.SQUARE - 0.5, 0.4
    zc = FLOOR_TOP + P.WALL_H / 2
    cells = [box(s, t, s, u, Y_SIDE + t / 2, zc + w) for u, w in _cells(int(P.FLOOR_X // P.SQUARE), int(P.WALL_H // P.SQUARE), 0, 0)]
    return union_all(cells)


def tour():
    """Tour du module bras, avec sa patte qui vient se clipser sur le rail du socle."""
    h = P.PIVOT_Z + 30
    t = box(P.TOWER_W, P.TOWER_D, h, 0, P.TOWER_Y, h / 2)
    t = t.cut(ycyl(22, P.TOWER_Y - P.TOWER_D / 2 - 1, P.TOWER_D + 2, 0, P.PIVOT_Z))
    zc = P.SOCLE_H / 2
    foot = box_span(-P.RAIL_W / 2 - 10, P.RAIL_W / 2 + 10, P.RAIL_Y + P.RAIL_T, P.TOWER_Y, 0, zc + P.RAIL_H / 2 + 6)
    lips = [box_span(sx * (P.RAIL_W / 2 + 10), sx * (P.RAIL_W / 2 - 2), P.RAIL_Y - 1, P.RAIL_Y + P.RAIL_T,
                     zc - P.RAIL_H / 2, zc + P.RAIL_H / 2 + 6) for sx in (-1, 1)]
    knob = ycyl(16, P.TOWER_Y - P.TOWER_D / 2 - 14, 14, 0, zc + P.RAIL_H / 2 + 14)
    return union_all([t, foot] + lips + [knob])


def motoreducteur_bras():
    y = P.TOWER_Y + P.TOWER_D / 2 + 22
    gb = box(50, 40, 50, 0, y, P.PIVOT_Z)
    m = box(P.NEMA, P.NEMA, P.NEMA_L, 0, y, P.PIVOT_Z - 25 - P.NEMA_L / 2)
    return gb.union(m)


def bras_a_zero():
    """Cadre du bras à 0° : radial, descente, traverse basse, potence et attache rapide."""
    a = P.ARM_PROFILE
    ya = P.ARM_PLANE_Y
    radial = box_span(-P.COUNTER_L, BAR_X + a / 2, ya - a / 2, ya + a / 2, P.PIVOT_Z - a / 2, P.PIVOT_Z + a / 2)
    drop = box_span(BAR_X - a / 2, BAR_X + a / 2, ya - a / 2, ya + a / 2, Z_LOW - a / 2, P.PIVOT_Z - a / 2)
    cross = box_span(BAR_X - a / 2, BAR_X + a / 2, PH_YC - a / 2, ya - a / 2, Z_LOW - a / 2, Z_LOW + a / 2)
    stem = box_span(BAR_X - a / 2, BAR_X + a / 2, PH_YC - a / 2, PH_YC + a / 2, Z_LOW + a / 2, PH_ZC)
    plate = box_span(PLATE_X0, PLATE_X1, PH_YC - 25, PH_YC + 25, PH_ZC - 25, PH_ZC + 25)
    counter = box_span(-P.COUNTER_L - 30, -P.COUNTER_L + 10, ya - 25, ya + 25, P.PIVOT_Z - 25, P.PIVOT_Z + 25)
    hub = ycyl(44, ya - a / 2 - 10, 10, 0, P.PIVOT_Z)
    shaft = ycyl(8, ya - a / 2, P.TOWER_Y + P.TOWER_D / 2 + 5 - (ya - a / 2), 0, P.PIVOT_Z)
    return union_all([radial, drop, cross, stem, plate, counter, hub, shaft])


def accessoire_magsafe():
    """Palet magnétique Ø56 collé au dos du téléphone, sous l'objectif."""
    puck = xcyl(56, ATTACH_X, 6, PH_YC, PH_ZC)
    return puck


def accessoire_pince():
    """Pince classique : barre au dos + deux mâchoires sur les grands bords, écran et objectif libres."""
    back = box_span(ATTACH_X, PH_X0, PH_YC - 10, PH_YC + 10, PH_ZLO - 8, PH_ZHI + 8)
    jaws = []
    for z_edge, z_lip in ((PH_ZLO - 4, PH_ZLO + 1), (PH_ZHI + 4, PH_ZHI - 1)):
        jaws.append(box_span(ATTACH_X, PH_X0 + P.PHONE_T + 3, PH_YC - 10, PH_YC + 10, z_edge - 4, z_edge + 4))
        jaws.append(box_span(PH_X0 + P.PHONE_T, PH_X0 + P.PHONE_T + 3, PH_YC - 10, PH_YC + 10, min(z_edge, z_lip), max(z_edge, z_lip)))
    return union_all([back] + jaws)


def telephone_a_zero():
    return box_span(PH_X0, PH_X0 + P.PHONE_T, PH_YLO, PH_YHI, PH_ZLO, PH_ZHI)


def ecran_a_zero():
    m = 3
    return box_span(PH_X0 + P.PHONE_T, PH_X0 + P.PHONE_T + 0.4, PH_YLO + m, PH_YHI - m, PH_ZLO + m, PH_ZHI - m)


def objectif_a_zero():
    bump = box_span(PH_X0 - 1.5, PH_X0, -12, 12, P.PIVOT_Z - 12, P.PIVOT_Z + 12)
    lens = xcyl(12, PH_X0 - 3, 1.6, 0, P.PIVOT_Z)
    return bump.union(lens)


def pose_bras(shape, elevation_deg):
    return shape.rotate((0, 0, P.PIVOT_Z), (0, 1, P.PIVOT_Z), -elevation_deg)


WHITE, BLACK = (0.94, 0.94, 0.92), (0.08, 0.08, 0.08)
PARTS = {
    "socle": (socle, (0.55, 0.57, 0.6)),
    "interface_rail": (interface_rail, (0.35, 0.37, 0.4)),
    "connecteur": (connecteur, (0.85, 0.7, 0.2)),
    "plateau_fixe": (plateau_fixe, WHITE),
    "damier_plateau_fixe": (damier_plateau_fixe, BLACK),
    "anneau_fixe": (anneau_fixe, (0.2, 0.2, 0.22)),
    "mur_arriere": (mur_arriere, WHITE),
    "damier_mur_arriere": (damier_mur_arriere, BLACK),
    "mur_cote": (mur_cote, WHITE),
    "damier_mur_cote": (damier_mur_cote, BLACK),
}
MODULE_PARTS = {
    "tour": (tour, (0.62, 0.66, 0.72)),
    "motoreducteur_bras": (motoreducteur_bras, (0.3, 0.3, 0.32)),
}
ARM_PARTS = {
    "bras": (bras_a_zero, (0.75, 0.78, 0.82)),
    "telephone": (telephone_a_zero, (0.15, 0.15, 0.17)),
    "ecran": (ecran_a_zero, (0.25, 0.5, 0.9)),
    "objectif": (objectif_a_zero, (0.02, 0.02, 0.02)),
}
ACCESSOIRES = {
    "magsafe": (accessoire_magsafe, (0.95, 0.55, 0.15)),
    "pince": (accessoire_pince, (0.95, 0.55, 0.15)),
}


def build(elevation, accessoire="magsafe", with_box=True, with_arm=True, version="motorise"):
    import plateau
    global FLOOR_TOP
    shapes = {}
    saved = (P.FLOOR_Z, FLOOR_TOP)
    if version == "manuel":
        P.FLOOR_Z = P.MANUAL_BASE_H
        FLOOR_TOP = P.FLOOR_Z + P.PANEL_T
    for name, (fn, color) in PARTS.items():
        if not with_box and ("mur" in name):
            continue
        if version == "manuel" and name in ("socle", "interface_rail", "connecteur"):
            continue
        shapes[name] = (fn(), color)
    P.FLOOR_Z, FLOOR_TOP = saved
    shapes.update(plateau.parts(version))
    if version == "manuel":
        return shapes
    if not with_arm:
        return shapes
    for name, (fn, color) in MODULE_PARTS.items():
        shapes[name] = (fn(), color)
    for name, (fn, color) in ARM_PARTS.items():
        shapes[name] = (pose_bras(fn(), elevation), color)
    fn, color = ACCESSOIRES[accessoire]
    shapes["accessoire_" + accessoire] = (pose_bras(fn(), elevation), color)
    return shapes


def export(size, elevation, accessoire):
    set_size(size)
    step_dir = os.path.join(ROOT, "step", size)
    os.makedirs(step_dir, exist_ok=True)
    for f in os.listdir(step_dir):
        if f.endswith(".step"):
            os.remove(os.path.join(step_dir, f))
    assy = cq.Assembly(name="scanner_%s" % size)
    for name, (wp, color) in build(elevation, accessoire).items():
        assy.add(wp, name=name, color=cq.Color(*color))
    assy.export(os.path.join(step_dir, "assemblage_%s_el%02d_%s.step" % (size, int(elevation), accessoire)))
    import plateau
    assy = cq.Assembly(name="starter_manuel_%s" % size)
    for name, (wp, color) in build(0, version="manuel").items():
        assy.add(wp, name=name, color=cq.Color(*color))
    assy.export(os.path.join(step_dir, "assemblage_%s_manuel.step" % size))
    for v in ("motorise", "manuel"):
        for name, (wp, _) in plateau.parts(v).items():
            if name in ("anneau_code", "disque_mire") and v == "manuel":
                continue
            cq.exporters.export(wp, os.path.join(step_dir, "%s%s.step" % (name, "_manuel" if v == "manuel" and name in ("palier", "axe", "roulements", "plateau_tournant", "aimants_disque") else "")))
    singles = {**PARTS, **MODULE_PARTS, **ARM_PARTS, **{"accessoire_" + k: v for k, v in ACCESSOIRES.items()}}
    for name, (fn, _) in singles.items():
        if name.startswith("damier") or name in ("ecran", "objectif"):
            continue
        cq.exporters.export(fn(), os.path.join(step_dir, name + ".step"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--taille", choices=["S", "M", "L", "toutes"], default="toutes")
    ap.add_argument("--elevation", type=float, default=P.ELEVATION_DEG)
    ap.add_argument("--accessoire", choices=list(ACCESSOIRES), default="magsafe")
    args = ap.parse_args()
    for size in (["S", "M", "L"] if args.taille == "toutes" else [args.taille]):
        export(size, args.elevation, args.accessoire)
    print("ok")
