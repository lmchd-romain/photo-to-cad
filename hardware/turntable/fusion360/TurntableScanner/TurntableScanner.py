"""Script Fusion 360 : prototype MVP du scanner à plateau tournant.

Installation : Utilitaires > Scripts et compléments > « + » > dossier TurntableScanner, puis Exécuter.
Crée un nouveau document avec des paramètres utilisateur (Modifier > Paramètres) et un composant par pièce.
Les cotes sont pilotées par les paramètres : changez-les puis relancez le calcul.
Repère : origine au centre du socle, au sol. Z vers le haut. Le bras pivote autour d'un axe // Y
qui passe par (0, 0, pivot_z). À 0° le téléphone est sur +X.
"""
import math
import traceback

import adsk.core
import adsk.fusion

# nom, expression, unité, commentaire
PARAMS = [
    ("base_d", "250 mm", "mm", "Diametre du socle"),
    ("base_h", "50 mm", "mm", "Hauteur du socle"),
    ("wall", "3 mm", "mm", "Epaisseur de paroi"),
    ("bearing_h", "8 mm", "mm", "Hauteur roulement lazy susan"),
    ("platter_d", "200 mm", "mm", "Diametre plateau tournant"),
    ("platter_t", "6 mm", "mm", "Epaisseur plateau tournant"),
    ("pivot_above", "60 mm", "mm", "Axe du bras au-dessus du plateau"),
    ("pivot_z", "base_h + bearing_h + platter_t + pivot_above", "mm", "Hauteur de l'axe du bras"),
    ("arm_r", "300 mm", "mm", "Rayon camera"),
    ("arm_a", "20 mm", "mm", "Profile alu du bras"),
    ("arm_y", "-110 mm", "mm", "Plan du bras radial"),
    ("counter_l", "120 mm", "mm", "Longueur du contrepoids"),
    ("tower_y", "-140 mm", "mm", "Position de la tour"),
    ("tower_w", "40 mm", "mm", "Largeur tour (X)"),
    ("tower_d", "30 mm", "mm", "Profondeur tour (Y)"),
    ("elevation", "30 deg", "deg", "Pose d'affichage du bras"),
]


def P(design, name):
    """Valeur d'un paramètre en cm (unité interne de Fusion) ou en radians."""
    return design.userParameters.itemByName(name).value


def new_comp(root, name):
    occ = root.occurrences.addNewComponent(adsk.core.Matrix3D.create())
    occ.component.name = name
    return occ


def extrude_profile(comp, sketch, distance_cm, op=adsk.fusion.FeatureOperations.NewBodyFeatureOperation, idx=None):
    prof = sketch.profiles.item(0) if idx is None else sketch.profiles.item(idx)
    ext_in = comp.features.extrudeFeatures.createInput(prof, op)
    ext_in.setDistanceExtent(False, adsk.core.ValueInput.createByReal(distance_cm))
    return comp.features.extrudeFeatures.add(ext_in)


def offset_plane(comp, base_plane, offset_cm):
    pin = comp.constructionPlanes.createInput()
    pin.setByOffset(base_plane, adsk.core.ValueInput.createByReal(offset_cm))
    return comp.constructionPlanes.add(pin)


def cylinder(comp, d_cm, h_cm, z0_cm, x_cm=0.0, y_cm=0.0, name=None):
    pl = offset_plane(comp, comp.xYConstructionPlane, z0_cm) if z0_cm else comp.xYConstructionPlane
    sk = comp.sketches.add(pl)
    sk.sketchCurves.sketchCircles.addByCenterRadius(adsk.core.Point3D.create(x_cm, y_cm, 0), d_cm / 2)
    body = extrude_profile(comp, sk, h_cm).bodies.item(0)
    if name:
        body.name = name
    return body


def ring(comp, d_out, d_in, h_cm, z0_cm, name=None):
    pl = offset_plane(comp, comp.xYConstructionPlane, z0_cm) if z0_cm else comp.xYConstructionPlane
    sk = comp.sketches.add(pl)
    c = adsk.core.Point3D.create(0, 0, 0)
    sk.sketchCurves.sketchCircles.addByCenterRadius(c, d_out / 2)
    sk.sketchCurves.sketchCircles.addByCenterRadius(c, d_in / 2)
    # le profil annulaire est celui qui a la plus petite surface parmi ceux qui touchent le cercle exterieur
    best = None
    for i in range(sk.profiles.count):
        p = sk.profiles.item(i)
        a = p.areaProperties().area
        if p.profileLoops.count == 2 and (best is None or a < best[1]):
            best = (i, a)
    body = extrude_profile(comp, sk, h_cm, idx=best[0]).bodies.item(0)
    if name:
        body.name = name
    return body


def box(comp, sx, sy, sz, cx, cy, cz, name=None):
    pl = offset_plane(comp, comp.xYConstructionPlane, cz - sz / 2)
    sk = comp.sketches.add(pl)
    sk.sketchCurves.sketchLines.addTwoPointRectangle(
        adsk.core.Point3D.create(cx - sx / 2, cy - sy / 2, 0),
        adsk.core.Point3D.create(cx + sx / 2, cy + sy / 2, 0))
    body = extrude_profile(comp, sk, sz).bodies.item(0)
    if name:
        body.name = name
    return body


def run(context):
    ui = None
    try:
        app = adsk.core.Application.get()
        ui = app.userInterface
        doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        design = adsk.fusion.Design.cast(app.activeProduct)
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        doc.name = "Scanner plateau tournant MVP"
        root = design.rootComponent

        for name, expr, unit, comment in PARAMS:
            design.userParameters.add(name, adsk.core.ValueInput.createByString(expr), unit, comment)

        g = lambda n: P(design, n)  # noqa: E731
        base_d, base_h, wall = g("base_d"), g("base_h"), g("wall")
        bearing_h, platter_d, platter_t = g("bearing_h"), g("platter_d"), g("platter_t")
        pivot_z, arm_r, a = g("pivot_z"), g("arm_r"), g("arm_a")
        arm_y, counter_l = g("arm_y"), g("counter_l")
        tower_y, tower_w, tower_d = g("tower_y"), g("tower_w"), g("tower_d")
        elevation = g("elevation")
        top_z = base_h + bearing_h + platter_t

        # Socle : cylindre creux + patte de tour
        socle = new_comp(root, "Socle").component
        cylinder(socle, base_d, base_h, 0, name="Socle")
        pocket = cylinder(socle, base_d - 2 * wall, base_h - wall, 0, name="poche")
        comb = socle.features.combineFeatures
        tools = adsk.core.ObjectCollection.create()
        tools.add(pocket)
        ci = comb.createInput(socle.bRepBodies.itemByName("Socle"), tools)
        ci.operation = adsk.fusion.FeatureOperations.CutFeatureOperation
        comb.add(ci)
        box(socle, 6.0, 4.0, wall, 0, -12.0, wall / 2, name="Patte tour")

        # Mires (anneau fixe + disque sur le plateau), 1 mm
        mires = new_comp(root, "Mires ChArUco").component
        ring(mires, base_d - 0.2, platter_d + 0.6, 0.1, base_h, name="Mire fixe")
        cylinder(mires, platter_d - 0.2, 0.1, top_z, name="Mire plateau")

        # Roulement + plateau + couronne GT2
        plat = new_comp(root, "Plateau tournant").component
        ring(plat, 16.0, 11.0, bearing_h, base_h, name="Roulement lazy susan")
        cylinder(plat, platter_d, platter_t, top_z - platter_t, name="Plateau")
        ring(plat, 18.0, 16.8, 0.6, top_z - platter_t - 0.6, name="Couronne GT2")

        # Moteur plateau + électronique (encombrements)
        elec = new_comp(root, "Electronique").component
        box(elec, 4.23, 4.23, 4.0, -7.0, 0, wall + 2.2, name="NEMA17 plateau")
        box(elec, 8.0, 6.0, 1.5, 4.5, 3.5, wall + 1.0, name="Carte ESP32 + drivers")

        # Tour de pivot + motoréducteur
        tour = new_comp(root, "Tour").component
        h = pivot_z + 3.0
        box(tour, tower_w, tower_d, h, 0, tower_y, h / 2, name="Tour")
        y_gb = tower_y - tower_d / 2 - 2.2
        box(tour, 5.0, 4.0, 5.0, 0, y_gb, pivot_z, name="Reducteur vis sans fin")
        box(tour, 4.23, 4.23, 4.0, 0, y_gb, pivot_z - 2.5 - 2.0, name="NEMA17 bras")

        # Bras en L construit à 0°, puis tourné de 'elevation' autour de l'axe du pivot
        bras_occ = new_comp(root, "Bras")
        bras = bras_occ.component
        x_cross = arm_r + 0.4 + 0.6 + a / 2
        x_end = x_cross + a / 2
        x_start = -counter_l
        box(bras, x_end - x_start, a, a, (x_end + x_start) / 2, arm_y, pivot_z, name="Bras radial 20x20")
        cross_len = -arm_y + a / 2
        box(bras, a, cross_len, a, x_cross, arm_y + cross_len / 2 - a / 2, pivot_z, name="Traverse 20x20")
        box(bras, 4.0, 4.0, 4.0, x_start + 2.0, arm_y, pivot_z, name="Contrepoids")
        box(bras, 0.8, 7.5, 15.0, arm_r, 0, pivot_z, name="Telephone (encombrement)")

        m = adsk.core.Matrix3D.create()
        m.setToRotation(-elevation, adsk.core.Vector3D.create(0, 1, 0), adsk.core.Point3D.create(0, 0, pivot_z))
        bras_occ.transform = m
        if design.snapshots.hasPendingSnapshot:
            design.snapshots.add()

        app.activeViewport.fit()
        ui.messageBox("Prototype cree. Parametres : Modifier > Parametres.\n"
                      "Pour une autre pose du bras, changez 'elevation' et relancez le script.")
    except Exception:
        if ui:
            ui.messageBox("Echec :\n{}".format(traceback.format_exc()))
