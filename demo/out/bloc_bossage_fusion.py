# Enregistré dans le projet : analysis/fusion/bloc_bossage.py
# Fusion 360 : Utilitaires > Scripts et compléments > + > nouveau script « bloc_bossage », remplacer son contenu par ce code, Exécuter.

# Script Fusion 360 généré par photo-to-cad
# Objet : bloc_bossage
# Exécuter : Utilitaires > Scripts et compléments > « + » (créer depuis un fichier) ou coller dans un nouveau script.
# Cotes issues des photos (mm). Modifier les paramètres dans Modifier > Modifier les paramètres.
import traceback

import adsk.core
import adsk.fusion

NAME = 'bloc_bossage'
PARAMS = {'bloc_l': 90.0,
 'bloc_p': 60.0,
 'bloc_h': 40.0,
 'boss_d': 30.0,
 'boss_h': 25.0,
 'trou_d': 12.0,
 'boss_cx': 45.0,
 'boss_cy': 30.0}
FEATURES = [{'type': 'box',
  'x': 0,
  'y': 0,
  'z': 0,
  'l': 'bloc_l',
  'p': 'bloc_p',
  'h': 'bloc_h',
  'op': 'new'},
 {'type': 'cylinder',
  'cx': 'boss_cx',
  'cy': 'boss_cy',
  'z': 'bloc_h',
  'd': 'boss_d',
  'h': 'boss_h',
  'op': 'join'},
 {'type': 'hole',
  'cx': 'boss_cx',
  'cy': 'boss_cy',
  'z': 'bloc_h + boss_h',
  'd': 'trou_d',
  'depth': 'through'}]

MM = 0.1  # l'API Fusion travaille en cm


def P(x, y, z=0.0):
    return adsk.core.Point3D.create(x * MM, y * MM, z * MM)


def VI(expr):
    return adsk.core.ValueInput.createByString(str(expr))


def ev(design, expr):
    """Valeur en mm d'une expression (nombre, paramètre ou formule)."""
    um = design.unitsManager
    return um.evaluateExpression(str(expr), "mm") / MM


def offset_plane(root, design, z_expr):
    if ev(design, z_expr) == 0:
        return root.xYConstructionPlane
    pi = root.constructionPlanes.createInput()
    pi.setByOffset(root.xYConstructionPlane, VI(z_expr))
    return root.constructionPlanes.add(pi)


OPS = {
    "new": adsk.fusion.FeatureOperations.NewBodyFeatureOperation,
    "join": adsk.fusion.FeatureOperations.JoinFeatureOperation,
    "cut": adsk.fusion.FeatureOperations.CutFeatureOperation,
}


def extrude(root, prof, dist_expr, op, through_down=False):
    ex = root.features.extrudeFeatures
    inp = ex.createInput(prof, OPS[op])
    if through_down:
        inp.setAllExtent(adsk.fusion.ExtentDirections.NegativeExtentDirection)
    else:
        inp.setDistanceExtent(False, VI(dist_expr))
    return ex.add(inp)


def dim_point(sk, a, b, orient, text_pt, expr):
    d = sk.sketchDimensions.addDistanceDimension(a, b, orient, text_pt)
    d.parameter.expression = expr
    return d


def smallest_profile(sk):
    best = None
    for i in range(sk.profiles.count):
        pr = sk.profiles.item(i)
        a = pr.areaProperties().area
        if best is None or a < best[0]:
            best = (a, pr)
    return best[1]


def box(root, design, f, n):
    plane = offset_plane(root, design, f.get("z", 0))
    sk = root.sketches.add(plane)
    sk.name = "rect_%d" % n
    x, y = ev(design, f.get("x", 0)), ev(design, f.get("y", 0))
    l, p = ev(design, f["l"]), ev(design, f["p"])
    lines = sk.sketchCurves.sketchLines.addTwoPointRectangle(P(x, y), P(x + l, y + p))
    H = adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation
    V = adsk.fusion.DimensionOrientations.VerticalDimensionOrientation
    bottom = lines.item(0)
    side = lines.item(1)
    dim_point(sk, bottom.startSketchPoint, bottom.endSketchPoint, H, P(x + l / 2, y - 8), _e(f["l"]))
    dim_point(sk, side.startSketchPoint, side.endSketchPoint, V, P(x + l + 8, y + p / 2), _e(f["p"]))
    dim_point(sk, sk.originPoint, bottom.startSketchPoint, H, P(x / 2, y - 16), _e(f.get("x", 0)))
    dim_point(sk, sk.originPoint, bottom.startSketchPoint, V, P(x - 16, y / 2), _e(f.get("y", 0)))
    return extrude(root, sk.profiles.item(0), _e(f["h"]), f.get("op", "new"))


def circle(root, design, f, n, op, dist=None, through_down=False):
    plane = offset_plane(root, design, f.get("z", 0))
    sk = root.sketches.add(plane)
    sk.name = "cercle_%d" % n
    cx, cy, d = ev(design, f["cx"]), ev(design, f["cy"]), ev(design, f["d"])
    c = sk.sketchCurves.sketchCircles.addByCenterRadius(P(cx, cy), d / 2 * MM)
    dd = sk.sketchDimensions.addDiameterDimension(c, P(cx + d, cy + d))
    dd.parameter.expression = _e(f["d"])
    H = adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation
    V = adsk.fusion.DimensionOrientations.VerticalDimensionOrientation
    dim_point(sk, sk.originPoint, c.centerSketchPoint, H, P(cx / 2, cy - d - 10), _e(f["cx"]))
    dim_point(sk, sk.originPoint, c.centerSketchPoint, V, P(cx - d - 10, cy / 2), _e(f["cy"]))
    return extrude(root, smallest_profile(sk), dist, op, through_down)


def prism(root, design, f, n):
    plane = offset_plane(root, design, f.get("z", 0))
    sk = root.sketches.add(plane)
    sk.name = "contour_%d" % n
    pts = [P(ev(design, a), ev(design, b)) for a, b in f["points"]]
    lines = sk.sketchCurves.sketchLines
    for i in range(len(pts)):
        lines.addByTwoPoints(pts[i], pts[(i + 1) % len(pts)])
    return extrude(root, sk.profiles.item(0), _e(f["h"]), f.get("op", "join"))


def edges_of(root, which):
    body = root.bRepBodies.item(0)
    sel = adsk.core.ObjectCollection.create()
    for e in body.edges:
        g = e.geometry
        if which == "vertical" and isinstance(g, adsk.core.Line3D):
            v = e.startVertex.geometry.vectorTo(e.endVertex.geometry)
            v.normalize()
            if abs(v.z) > 0.999:
                sel.add(e)
        elif which == "all":
            sel.add(e)
    return sel


def fillet(root, design, f):
    edges = edges_of(root, f.get("edges", "vertical"))
    if edges.count == 0:
        return None
    fe = root.features.filletFeatures
    inp = fe.createInput()
    inp.addConstantRadiusEdgeSet(edges, VI(_e(f["r"])), True)
    return fe.add(inp)


def chamfer(root, design, f):
    edges = edges_of(root, f.get("edges", "vertical"))
    if edges.count == 0:
        return None
    ch = root.features.chamferFeatures
    inp = ch.createInput2()
    inp.chamferEdgeSets.addEqualDistanceChamferEdgeSet(edges, VI(_e(f["d"])), True)
    return ch.add(inp)


def _e(v):
    if isinstance(v, (int, float)):
        return "%g mm" % v
    s = str(v).strip()
    try:
        float(s)
        return s + " mm"
    except ValueError:
        return s


def run(context):
    app = adsk.core.Application.get()
    ui = app.userInterface
    try:
        app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        design = adsk.fusion.Design.cast(app.activeProduct)
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        ups = design.userParameters
        for k, v in PARAMS.items():
            p = ups.itemByName(k)
            if p:
                p.expression = "%g mm" % v
            else:
                ups.add(k, VI("%g mm" % v), "mm", "photo-to-cad")
        root = design.rootComponent
        root.name = NAME
        for n, f in enumerate(FEATURES):
            t = f["type"]
            if t == "box":
                box(root, design, f, n)
            elif t == "cylinder":
                circle(root, design, f, n, f.get("op", "join"), _e(f["h"]))
            elif t == "hole":
                if f.get("depth", "through") == "through":
                    circle(root, design, f, n, "cut", through_down=True)
                else:
                    circle(root, design, f, n, "cut", "-(" + _e(f["depth"]) + ")")
            elif t == "prism":
                prism(root, design, f, n)
            elif t == "fillet":
                fillet(root, design, f)
            elif t == "chamfer":
                chamfer(root, design, f)
        app.activeViewport.fit()
        ui.messageBox("Modèle « %s » créé : %d paramètres, %d opérations." % (NAME, len(PARAMS), len(FEATURES)))
    except Exception:
        if ui:
            ui.messageBox("Échec :\n" + traceback.format_exc())
