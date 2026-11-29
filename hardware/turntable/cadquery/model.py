"""Modèle CadQuery du prototype MVP du scanner à plateau tournant.

Usage : python cadquery/model.py [--elevation 30]
Produit step/*.step (une pièce par fichier + assemblage) et renders/*.png.
Les fichiers STEP s'importent directement dans Fusion 360.
"""
import argparse
import math
import os
import sys

import cadquery as cq

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import params as P  # noqa: E402


def cyl(d, h, z0=0.0, x=0.0, y=0.0):
    return cq.Workplane("XY").workplane(offset=z0).center(x, y).circle(d / 2).extrude(h)


def box(sx, sy, sz, cx, cy, cz):
    return cq.Workplane("XY").box(sx, sy, sz).translate((cx, cy, cz))


def socle():
    outer = cyl(P.BASE_D, P.BASE_H)
    pocket = cyl(P.BASE_D - 2 * P.WALL, P.BASE_H - P.WALL, z0=0)
    body = outer.cut(pocket)
    # passage de la poulie moteur vers la couronne
    body = body.cut(cyl(30, P.WALL + 2, z0=P.BASE_H - P.WALL - 1, x=-70))
    # patte de fixation de la tour
    foot = box(P.TOWER_FOOT, 40, P.WALL, 0, -120, P.WALL / 2)
    return body.union(foot)


def mire_fixe():
    """Anneau de mire ChArUco collé sur le socle, autour du plateau tournant."""
    ring = cyl(P.BASE_D - 2, 1.0, z0=P.BASE_H).cut(cyl(P.PLATTER_D + 6, 1.0, z0=P.BASE_H))
    return ring


def roulement():
    z0 = P.BASE_H
    return cyl(160, P.BEARING_H, z0=z0).cut(cyl(110, P.BEARING_H, z0=z0))


def plateau():
    z_top = P.PLATTER_TOP_Z
    disc = cyl(P.PLATTER_D, P.PLATTER_T, z0=z_top - P.PLATTER_T)
    ring = cyl(P.RING_D, P.RING_T, z0=z_top - P.PLATTER_T - P.RING_T).cut(
        cyl(P.RING_D - 12, P.RING_T, z0=z_top - P.PLATTER_T - P.RING_T))
    return disc.union(ring)


def mire_plateau():
    return cyl(P.PLATTER_D - 2, 1.0, z0=P.PLATTER_TOP_Z)


def moteur_plateau():
    m = box(P.NEMA, P.NEMA, P.NEMA_L, -70, 0, P.WALL + P.NEMA_L / 2 + 2)
    pulley = cyl(16, 12, z0=P.WALL + P.NEMA_L + 2, x=-70)
    return m.union(pulley)


def electronique():
    return box(80, 60, 15, 45, 35, P.WALL + 10)


def tour():
    h = P.PIVOT_Z + 30
    t = box(P.TOWER_W, P.TOWER_D, h, 0, P.TOWER_Y, h / 2)
    # alésage pour deux roulements 608 (Ø22) sur l'axe du pivot
    bore = (cq.Workplane("XZ").workplane(offset=-P.TOWER_Y - P.TOWER_D / 2)
            .center(0, P.PIVOT_Z).circle(11).extrude(P.TOWER_D))
    return t.cut(bore)


def motoreducteur_bras():
    y = P.TOWER_Y - P.TOWER_D / 2 - 22
    gb = box(50, 40, 50, 0, y, P.PIVOT_Z)
    m = box(P.NEMA, P.NEMA, P.NEMA_L, 0, y, P.PIVOT_Z - 25 - P.NEMA_L / 2)
    return gb.union(m)


def bras_a_zero():
    """Bras en L à l'élévation 0° (téléphone sur +X)."""
    a = P.ARM_PROFILE
    y_arm = P.ARM_PLANE_Y
    x_cross = P.ARM_R + P.PHONE_T / 2 + 6 + a / 2
    x_end = x_cross + a / 2
    x_start = -P.COUNTER_L
    radial = box(x_end - x_start, a, a, (x_end + x_start) / 2, y_arm, P.PIVOT_Z)
    cross_len = 0 - y_arm + a / 2
    cross = box(a, cross_len, a, x_cross, y_arm + cross_len / 2 - a / 2, P.PIVOT_Z)
    # moyeu + arbre vers la tour
    hub = (cq.Workplane("XZ").workplane(offset=-(y_arm - a / 2))
           .center(0, P.PIVOT_Z).circle(22).extrude(12))
    shaft = (cq.Workplane("XZ").workplane(offset=-(y_arm - a / 2))
             .center(0, P.PIVOT_Z).circle(4).extrude(-(y_arm - a / 2 - (P.TOWER_Y - P.TOWER_D / 2 - 30)) * -1))
    counter = box(40, 40, 40, x_start + 20, y_arm, P.PIVOT_Z)
    # pince téléphone : deux mâchoires
    jaw_x = P.ARM_R + P.PHONE_T / 2 + 3
    jaws = (box(12, 10, 30, jaw_x, P.PHONE_W / 2 + 5, P.PIVOT_Z)
            .union(box(12, 10, 30, jaw_x, -P.PHONE_W / 2 - 5, P.PIVOT_Z))
            .union(box(6, P.PHONE_W + 20, 20, x_cross - a / 2 - 3, 0, P.PIVOT_Z)))
    return radial.union(cross).union(hub).union(shaft).union(counter).union(jaws)


def telephone_a_zero():
    return box(P.PHONE_T, P.PHONE_W, P.PHONE_H, P.ARM_R, 0, P.PIVOT_Z)


def pose_bras(shape, elevation_deg):
    return shape.rotate((0, 0, P.PIVOT_Z), (0, 1, P.PIVOT_Z), -elevation_deg)


PARTS = {
    "socle": (socle, (0.85, 0.85, 0.82)),
    "mire_fixe": (mire_fixe, (0.15, 0.15, 0.15)),
    "roulement": (roulement, (0.6, 0.6, 0.65)),
    "plateau": (plateau, (0.95, 0.95, 0.95)),
    "mire_plateau": (mire_plateau, (0.25, 0.25, 0.25)),
    "moteur_plateau": (moteur_plateau, (0.3, 0.3, 0.32)),
    "electronique": (electronique, (0.1, 0.5, 0.2)),
    "tour": (tour, (0.85, 0.85, 0.82)),
    "motoreducteur_bras": (motoreducteur_bras, (0.3, 0.3, 0.32)),
}
ARM_PARTS = {
    "bras": (bras_a_zero, (0.75, 0.78, 0.82)),
    "telephone": (telephone_a_zero, (0.12, 0.12, 0.14)),
}


def build(elevation):
    shapes = {}
    for name, (fn, color) in PARTS.items():
        shapes[name] = (fn(), color)
    for name, (fn, color) in ARM_PARTS.items():
        shapes[name] = (pose_bras(fn(), elevation), color)
    return shapes


def export(shapes, elevation):
    step_dir = os.path.join(ROOT, "step")
    os.makedirs(step_dir, exist_ok=True)
    assy = cq.Assembly(name="scanner_plateau_tournant")
    for name, (wp, color) in shapes.items():
        assy.add(wp, name=name, color=cq.Color(*color))
    assy.save(os.path.join(step_dir, "assemblage_el%02d.step" % int(elevation)))
    for name, (fn, _) in {**PARTS, **ARM_PARTS}.items():
        cq.exporters.export(fn(), os.path.join(step_dir, name + ".step"))


def render(shapes, path, elev_view, azim_view, title):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    fig = plt.figure(figsize=(8, 8), dpi=150)
    ax = fig.add_subplot(111, projection="3d")
    import numpy as np
    all_polys, all_fc = [], []
    for name, (wp, color) in shapes.items():
        verts, tris = wp.val().tessellate(0.5, 0.3)
        pts = [(v.x, v.y, v.z) for v in verts]
        polys = [[pts[i] for i in t] for t in tris]
        if not polys:
            print("vide:", name)
            continue
        import numpy as np
        arr = np.array(polys)
        n = np.cross(arr[:, 1] - arr[:, 0], arr[:, 2] - arr[:, 0])
        n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
        light = np.array([-0.4, -0.6, 0.7]); light /= np.linalg.norm(light)
        k = 0.45 + 0.55 * np.abs(n @ light)
        fc = np.clip(np.outer(k, color), 0, 1)
        all_polys.extend(polys)
        all_fc.extend(fc)
    pc = Poly3DCollection(all_polys, facecolors=all_fc, edgecolors=all_fc, linewidths=0.2)
    ax.add_collection3d(pc)
    lim = 210
    ax.set_xlim(-lim + 90, lim + 90)
    ax.set_ylim(-lim - 20, lim - 20)
    ax.set_zlim(0, 2 * lim)
    ax.set_box_aspect((1, 1, 1))
    ax.view_init(elev=elev_view, azim=azim_view)
    ax.set_axis_off()
    ax.set_title(title, fontsize=11)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--elevation", type=float, default=P.ELEVATION_DEG)
    ap.add_argument("--no-render", action="store_true")
    args = ap.parse_args()
    shapes = build(args.elevation)
    export(shapes, args.elevation)
    if not args.no_render:
        rdir = os.path.join(ROOT, "renders")
        os.makedirs(rdir, exist_ok=True)
        for el in (0, 45, 90):
            s = build(el)
            render(s, os.path.join(rdir, "vue_el%02d.png" % el), 22, -60,
                   "Bras à %d°  (rayon caméra %d mm, plateau Ø%d mm)" % (el, P.ARM_R, P.PLATTER_D))
    print("ok")
