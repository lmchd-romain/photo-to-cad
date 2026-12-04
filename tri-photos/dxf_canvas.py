"""Toile qui enregistre les dessins de feuilles_orientation.page() en DXF (ezdxf), en mm, au lieu d'un PDF.

Gère ce que page() utilise : rect, chemins fermés (polygones), line, drawImage (repères ArUco : cases noires en
hachures pleines), textes (TEXT, police Arial Bold), translate/rotate/scale, setDash (traits découpés).
Couleurs en vraies couleurs RVB (le DXF ne connaît pas le CMJN) ; épaisseurs de trait en largeur de polyligne.
"""
import math

import ezdxf
import numpy as np
from ezdxf.enums import TextEntityAlignment
from reportlab.lib.units import mm

PT = 1 / mm   # pt -> mm


class _Chemin:
    def __init__(self):
        self.polys, self.cour = [], []

    def moveTo(self, x, y):
        if self.cour:
            self.polys.append(self.cour)
        self.cour = [(x, y)]

    def lineTo(self, x, y):
        self.cour.append((x, y))

    def close(self):
        if self.cour:
            self.polys.append(self.cour)
        self.cour = []

    def rect(self, x, y, w, h):
        self.polys.append([(x, y), (x + w, y), (x + w, y + h), (x, y + h)])


class CanvasDXF:
    def __init__(self, calque="VISUEL"):
        self.doc = ezdxf.new("R2010", setup=True)
        self.doc.units = ezdxf.units.MM
        self.msp = self.doc.modelspace()
        self.calque = calque
        self.doc.layers.add(calque)
        if "ArialBold" not in self.doc.styles:
            self.doc.styles.add("ArialBold", font="arialbd.ttf")
        self.m = np.eye(3)
        self.pile = []
        self.fill = (0, 0, 0)
        self.stroke = (0, 0, 0)
        self.lw = 1.0
        self.dash = None
        self.font_size = 12

    # --- état ---
    def saveState(self):
        self.pile.append((self.m.copy(), self.fill, self.stroke, self.lw, self.dash, self.font_size))

    def restoreState(self):
        self.m, self.fill, self.stroke, self.lw, self.dash, self.font_size = self.pile.pop()

    def translate(self, dx, dy):
        self.m = self.m @ np.array([[1, 0, dx], [0, 1, dy], [0, 0, 1]])

    def rotate(self, deg):
        a = math.radians(deg)
        self.m = self.m @ np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])

    def scale(self, sx, sy):
        self.m = self.m @ np.diag([sx, sy, 1])

    @staticmethod
    def _rgb(col):
        r, g, b = col.rgb()
        return (round(r * 255), round(g * 255), round(b * 255))

    def setFillColor(self, col, alpha=None):
        self.fill = self._rgb(col)

    def setStrokeColor(self, col, alpha=None):
        self.stroke = self._rgb(col)

    def setLineWidth(self, w):
        self.lw = w

    def setDash(self, on=None, off=None):
        self.dash = None if on is None else (on, off if off is not None else on)

    def setFont(self, nom, taille):
        self.font_size = taille

    def setStrokeAlpha(self, a):
        pass

    def setFillAlpha(self, a):
        pass

    def setStrokeOverprint(self, v):
        pass

    # --- géométrie ---
    def _pt(self, x, y):
        v = self.m @ np.array([x, y, 1.0])
        return (v[0] * PT, v[1] * PT)

    def _hachure(self, pts, rgb):
        h = self.msp.add_hatch(dxfattribs={"layer": self.calque})
        h.rgb = rgb
        h.paths.add_polyline_path([self._pt(*p) for p in pts], is_closed=True)

    def _trait(self, pts, ferme=False):
        largeur = self.lw * abs(np.linalg.det(self.m[:2, :2])) ** 0.5 * PT
        e = self.msp.add_lwpolyline([self._pt(*p) for p in pts], close=ferme, dxfattribs={"layer": self.calque})
        e.rgb = self.stroke
        e.dxf.const_width = largeur

    def rect(self, x, y, w, h, stroke=1, fill=0):
        pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
        if fill:
            self._hachure(pts, self.fill)
        if stroke:
            self._trait(pts, True)

    def beginPath(self):
        return _Chemin()

    def drawPath(self, p, stroke=1, fill=0, fillMode=None):
        p.close()
        for poly in p.polys:
            if fill:
                self._hachure(poly, self.fill)
            if stroke:
                self._trait(poly, True)

    def line(self, x1, y1, x2, y2):
        if not self.dash:
            self._trait([(x1, y1), (x2, y2)])
            return
        on, off = self.dash
        lg = math.hypot(x2 - x1, y2 - y1)
        ux, uy = (x2 - x1) / lg, (y2 - y1) / lg
        t = 0.0
        while t < lg:
            t2 = min(t + on, lg)
            self._trait([(x1 + ux * t, y1 + uy * t), (x1 + ux * t2, y1 + uy * t2)])
            t = t2 + off

    def drawImage(self, img, x, y, w, h, **kw):
        """Repère ArUco : image carrée en cases (7 × 7 pour le 5x5 avec sa bordure) -> une hachure par case noire."""
        im = img._image if hasattr(img, "_image") else img
        g = np.asarray(im.convert("CMYK"))[:, :, 3] if im.mode == "CMYK" else 255 - np.asarray(im.convert("L"))
        n = 7
        cel = g.shape[0] / n
        for i in range(n):
            for j in range(n):
                if g[int((i + 0.5) * cel), int((j + 0.5) * cel)] > 127:      # noir
                    cx, cy = x + j * w / n, y + h - (i + 1) * h / n
                    self._hachure([(cx, cy), (cx + w / n, cy), (cx + w / n, cy + h / n), (cx, cy + h / n)], (0, 0, 0))

    def _texte(self, x, y, s, align):
        hauteur = self.font_size * 0.716 * abs(np.linalg.det(self.m[:2, :2])) ** 0.5 * PT   # hauteur des capitales
        angle = math.degrees(math.atan2(self.m[1, 0], self.m[0, 0]))
        t = self.msp.add_text(s, height=hauteur, rotation=angle, dxfattribs={"layer": self.calque, "style": "ArialBold"})
        t.rgb = self.fill
        t.set_placement(self._pt(x, y), align=align)

    def drawCentredString(self, x, y, s, **kw):
        self._texte(x, y, s, TextEntityAlignment.CENTER)

    def drawString(self, x, y, s, **kw):
        self._texte(x, y, s, TextEntityAlignment.LEFT)

    def drawRightString(self, x, y, s, **kw):
        self._texte(x, y, s, TextEntityAlignment.RIGHT)

    def showPage(self):
        pass

    def saveas(self, chemin):
        self.doc.saveas(chemin)
