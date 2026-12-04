"""Plateau tournant détaillé, versions motorisée et manuelle, pour les tailles S, M, L.

Empilement (de haut en bas) : disque de mire + anneau codé, plateau (crans dessous), moyeu,
poulie GT2 vissée sous le moyeu, palier à deux roulements, aimant au bout de l'axe, AS5600 sur la carte.
Repère : origine au centre du plateau, au sol, Z vers le haut, 0° mécanique = axe +X.
"""
import math

import cadquery as cq

import model as M

P = M.P

PETG = (0.86, 0.88, 0.93)
STEEL = (0.62, 0.64, 0.68)
DARK = (0.22, 0.22, 0.24)


def _ring(d_out, d_in, z0, h):
    return M.zcyl(d_out, z0, h).cut(M.zcyl(d_in, z0 - 1, h + 2))


class Stack:
    """Cotes en Z de l'empilement pour une version donnée."""

    def __init__(self, version):
        self.version = version
        self.floor_z = P.SOCLE_H if version == "motorise" else P.MANUAL_BASE_H
        self.plate_top = self.floor_z + P.PANEL_T
        self.top = self.plate_top + P.PLATTER_GAP              # dessus du plateau tournant
        self.disc_bot = self.top - P.PLATTER_T
        self.hub_bot = self.disc_bot - P.HUB_L
        self.notch_bot = self.disc_bot - 4.0                    # anneau de crans, 4 mm sous le plateau
        self.pulley_top = self.disc_bot - 5.0                   # poulie sous l'anneau de crans
        self.pulley_bot = self.pulley_top - 7.0
        od, _, w = P.BRG
        self.h_top = self.hub_bot - 0.5                         # dessus du palier
        spacing = P.BRG_SPACING if version == "motorise" else P.MANUAL_SPACING
        self.b1 = (self.h_top - w, self.h_top)                  # roulement haut
        self.b2 = (self.h_top - w - spacing, self.h_top - spacing)   # roulement bas
        self.h_bot = self.b2[0] - 1.0
        self.shaft_top = self.top - 2.0
        self.shaft_bot = self.b2[0] - 1.0
        self.magnet = (self.shaft_bot - 2.5, self.shaft_bot)
        self.pcb_top = self.magnet[0] - 1.5
        self.pcb = (self.pcb_top - 1.6, self.pcb_top)


# ---------- pièces du plateau (communes manuel / motorisé) ----------
def plateau(st):
    R = P.PLATTER_D / 2
    w = P.RING_W
    disc = M.zcyl(P.PLATTER_D, st.disc_bot, P.PLATTER_T)
    # logement de 1 mm : anneau codé (R-2 .. R-2-w) et disque de mire (0 .. R-4-w), filet de 2 mm entre les deux
    disc = disc.cut(_ring(2 * (R - 2), 2 * (R - 2 - w), st.top - 1, 2))
    disc = disc.cut(M.zcyl(2 * (R - 4 - w), st.top - 1, 2))
    # encoche du détrompeur dans le filet, à 0° (+X)
    disc = disc.cut(M.box_span(R - 4 - w - 0.5, R - 2 - w + 0.5, -2, 2, st.top - 1, st.top + 1))
    # logements des 3 aimants du disque (15°, 135°, 255°) à 0,3 x rayon du disque
    rd = R - 4 - w
    for a in (15, 135, 255):
        x, y = 0.3 * rd * math.cos(math.radians(a)), 0.3 * rd * math.sin(math.radians(a))
        disc = disc.cut(M.zcyl(6.2, st.top - 3.2, 3, x, y))
    # moyeu + alésage d'axe + 4 trous de fixation de la poulie
    hub = M.zcyl(P.HUB_D, st.hub_bot, P.HUB_L)
    body = disc.union(hub)
    # nervures radiales sous le plateau (6)
    for k in range(6):
        rib = M.box_span(P.HUB_D / 2 - 1, R - 12, -1.2, 1.2, st.disc_bot - 3, st.disc_bot)
        body = body.union(rib.rotate((0, 0, 0), (0, 0, 1), 30 + 60 * k))
    # anneau de crans : 36 encoches en V sous l'anneau, au rayon R-8
    ring = _ring(2 * (R - 5), 2 * (R - 11), st.notch_bot, 4.0)
    groove = (cq.Workplane("YZ").polyline([(-1.5, st.notch_bot - 0.01), (1.5, st.notch_bot - 0.01), (0, st.notch_bot + 1.0)])
              .close().extrude(10).translate((R - 13, 0, 0)))
    for k in range(P.NOTCHES):
        ring = ring.cut(groove.rotate((0, 0, 0), (0, 0, 1), k * 360 / P.NOTCHES))
    body = body.union(ring)
    body = body.cut(M.zcyl(P.SHAFT_D, st.hub_bot - 1, P.HUB_L + P.PLATTER_T - 1))
    # vis pointeau M3 dans le moyeu
    body = body.cut(M.xcyl(2.5, 0, P.HUB_D / 2 + 1, 0, st.hub_bot + 5))
    return body


def anneau_code(st):
    R = P.PLATTER_D / 2
    return _ring(2 * (R - 2) - 0.2, 2 * (R - 2 - P.RING_W) + 0.2, st.top - 1, 0.8)


def disque_mire(st):
    R = P.PLATTER_D / 2
    rd = R - 4 - P.RING_W
    d = M.zcyl(2 * rd - 0.2, st.top - 1, 0.8)
    tab = M.box_span(rd - 1, R - 2 - P.RING_W, -1.8, 1.8, st.top - 1, st.top - 0.2)
    return d.union(tab)


def aimants_disque(st):
    R = P.PLATTER_D / 2
    rd = R - 4 - P.RING_W
    parts = []
    for a in (15, 135, 255):
        x, y = 0.3 * rd * math.cos(math.radians(a)), 0.3 * rd * math.sin(math.radians(a))
        parts.append(M.zcyl(6, st.top - 3.0, 2, x, y))
    return M.union_all(parts)


def axe(st):
    return M.zcyl(P.SHAFT_D, st.shaft_bot, st.shaft_top - st.shaft_bot)


def roulements(st):
    od, idd, w = P.BRG
    return _ring(od, idd, st.b1[0], w).union(_ring(od, idd, st.b2[0], w))


def palier(st):
    od, idd, w = P.BRG
    oh = od + 8
    tube = _ring(oh, od, st.h_bot, st.h_top - st.h_bot)
    spacer = _ring(od + 2, P.SHAFT_D + 2, st.b2[1], st.b1[0] - st.b2[1])
    flange = _ring(oh + 20, od - 2, st.h_bot, 3)
    legs = [M.zcyl(8, P.WALL, st.h_bot - P.WALL, (oh / 2 + 6) * math.cos(math.radians(a)),
                   (oh / 2 + 6) * math.sin(math.radians(a))) for a in (90, 210, 330)] if st.h_bot - P.WALL > 2 else []
    return M.union_all([tube, spacer, flange] + legs)


# ---------- entraînement (motorisé) ----------
def _pitch_d(teeth):
    return teeth * 2.0 / math.pi


def _gt2_profile(teeth, z0, h, x=0.0, y=0.0):
    """Poulie GT2 simplifiée : polygone à créneaux sur le diamètre extérieur."""
    od = _pitch_d(teeth) - 0.508
    ro, ri = od / 2, od / 2 - 0.75
    pts = []
    for k in range(teeth):
        a0 = 2 * math.pi * k / teeth
        da = 2 * math.pi / teeth
        for frac, r in ((0.0, ro), (0.55, ro), (0.6, ri), (0.95, ri)):
            a = a0 + frac * da
            pts.append((x + r * math.cos(a), y + r * math.sin(a)))
    return cq.Workplane("XY").workplane(offset=z0).polyline(pts).close().extrude(h)


def poulie_plateau(st):
    p = _gt2_profile(P.PULLEY_T, st.pulley_bot, 7.0)
    flange = M.zcyl(_pitch_d(P.PULLEY_T) + 3, st.pulley_bot - 1, 1)
    body = p.union(flange)
    # alésage : vient s'emmancher autour du moyeu, vissée par 4 vis M3
    body = body.cut(M.zcyl(P.HUB_D + 0.4, st.pulley_bot - 2, 12))
    return body


def moteur_pos():
    c = P.MOTOR_C
    return -c / math.sqrt(2), -c / math.sqrt(2)   # en diagonale vers l'arrière et le côté -Y


def moteur(st):
    x, y = moteur_pos()
    top = st.pulley_bot - 3
    body = M.box(P.NEMA, P.NEMA, P.MOTOR_L, x, y, top - P.MOTOR_L / 2)
    shaft = M.zcyl(5, top, st.pulley_top - top, x, y)
    return body.union(shaft)


def poulie_moteur(st):
    x, y = moteur_pos()
    teeth = _gt2_profile(20, st.pulley_bot, 7.0, x, y)
    hub = M.zcyl(16, st.pulley_bot - 3, 3, x, y)
    return teeth.union(hub).cut(M.zcyl(5, st.pulley_bot - 4, 12, x, y))


def courroie(st):
    """Courroie GT2 fermée de 6 mm, enroulée sur les deux poulies (épaisseur 1,4 mm)."""
    x2, y2 = moteur_pos()
    r1, r2 = _pitch_d(P.PULLEY_T) / 2, _pitch_d(20) / 2

    def hull(o):
        a1, a2 = r1 + o, r2 + o
        d = math.hypot(x2, y2)
        ux, uy = x2 / d, y2 / d
        phi = math.acos((a1 - a2) / d)
        pts = []
        for s in (1, -1):
            c, sn = math.cos(s * phi), math.sin(s * phi)
            vx, vy = ux * c - uy * sn, ux * sn + uy * c
            pts.append(((a1 * vx, a1 * vy), (x2 + a2 * vx, y2 + a2 * vy)))
        quad = [pts[0][0], pts[0][1], pts[1][1], pts[1][0]]
        z0 = st.pulley_bot + 0.5
        poly = cq.Workplane("XY").workplane(offset=z0).polyline(quad).close().extrude(6)
        return poly.union(M.zcyl(2 * a1, z0, 6)).union(M.zcyl(2 * a2, z0, 6, x2, y2))

    return hull(0.7).cut(hull(-0.7))


def carte_capteur(st):
    pcb = M.box_span(-35, 35, -25, 25, st.pcb[0], st.pcb[1])
    od = P.BRG[0] + 8
    for a in (90, 210, 330):
        x, y = (od / 2 + 6) * math.cos(math.radians(a)), (od / 2 + 6) * math.sin(math.radians(a))
        pcb = pcb.cut(M.zcyl(9, st.pcb[0] - 1, 4, x, y))
    return pcb


def as5600(st):
    return M.box_span(-2.5, 2.5, -2, 2, st.pcb[1], st.pcb[1] + 1.2)


def aimant_axe(st):
    return M.zcyl(6, st.magnet[0], 2.5)


# ---------- version manuelle ----------
def base_manuelle(st):
    h = P.MANUAL_BASE_H
    outer = M.box(P.SOCLE_X, P.SOCLE_Y, h, 0, 0, h / 2)
    pocket = M.box(P.SOCLE_X - 2 * P.WALL, P.SOCLE_Y - 2 * P.WALL, h - 2 * P.WALL, 0, 0, h / 2)
    body = outer.cut(pocket).cut(M.zcyl(M.HOLE_D, h - P.WALL - 1, P.WALL + 2))
    # bossage de la bille à ressort, à 180°
    R = P.PLATTER_D / 2
    boss = M.zcyl(12, P.WALL, st.notch_bot - 3 - P.WALL, -(R - 8), 0).cut(M.zcyl(5, P.WALL - 1, 60, -(R - 8), 0))
    return body.union(boss)


def bille_ressort(st):
    R = P.PLATTER_D / 2
    body = M.zcyl(5, st.notch_bot - 13, 12.6, -(R - 8), 0)
    ball = cq.Workplane("XY").sphere(1.5).translate((-(R - 8), 0, st.notch_bot - 0.4))
    return body.union(ball)


# ---------- assemblage ----------
def parts(version="motorise"):
    st = Stack(version)
    out = {
        "plateau_tournant": (plateau(st), PETG),
        "anneau_code": (anneau_code(st), (0.12, 0.12, 0.14)),
        "disque_mire": (disque_mire(st), (0.15, 0.35, 0.8)),
        "aimants_disque": (aimants_disque(st), STEEL),
        "axe": (axe(st), STEEL),
        "roulements": (roulements(st), (0.75, 0.77, 0.8)),
        "palier": (palier(st), (0.95, 0.6, 0.2)),
    }
    if version == "motorise":
        out.update({
            "poulie_plateau": (poulie_plateau(st), (0.35, 0.55, 0.9)),
            "poulie_moteur": (poulie_moteur(st), (0.8, 0.8, 0.82)),
            "courroie": (courroie(st), (0.1, 0.1, 0.1)),
            "moteur_plateau": (moteur(st), DARK),
            "carte_principale": (carte_capteur(st), (0.1, 0.5, 0.2)),
            "as5600": (as5600(st), (0.05, 0.05, 0.05)),
            "aimant_axe": (aimant_axe(st), (0.8, 0.15, 0.15)),
        })
    else:
        out.update({
            "base_manuelle": (base_manuelle(st), (0.55, 0.57, 0.6)),
            "bille_ressort": (bille_ressort(st), STEEL),
        })
    return out


if __name__ == "__main__":
    import sys
    for size in ("S", "M", "L"):
        M.set_size(size)
        for v in ("motorise", "manuel"):
            st = Stack(v)
            pr = parts(v)
            print(size, v, "pcb/floor", round(st.pcb[0], 1), "shaft_bot", round(st.shaft_bot, 1), "top", st.top, len(pr))
