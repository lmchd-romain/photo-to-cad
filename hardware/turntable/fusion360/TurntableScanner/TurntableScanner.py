"""Script Fusion 360 : prototype MVP du scanner à plateau tournant.

Installation : Utilitaires > Scripts et compléments > « + » > dossier TurntableScanner, puis Exécuter.
Crée un nouveau document avec des paramètres utilisateur (Modifier > Paramètres) et un composant par sous-ensemble :
socle, boîte 3 faces (plateau fixe percé, mur arrière, mur de côté), plateau tournant, électronique, tour, bras
avec téléphone en paysage (écran vers l'utilisateur) et deux accessoires (MagSafe visible, pince masquée).
Valeurs par défaut : taille M. Tailles S et L : changer les paramètres (voir params.py) ou ouvrir step/S et step/L.
Repère : origine au centre du plateau tournant, au sol, Z vers le haut, caméra côté +X.
Le bras pivote autour d'un axe // Y passant par (0, 0, pivot). Pour une autre pose, changer 'elevation' et relancer.
"""
import math
import traceback

import adsk.core
import adsk.fusion

# nom, expression, unité, commentaire
PARAMS = [
    ("socle_x", "230 mm", "mm", "Socle, profondeur (axe camera)"),
    ("socle_y", "317 mm", "mm", "Socle, largeur"),
    ("socle_h", "50 mm", "mm", "Socle, hauteur"),
    ("wall", "3 mm", "mm", "Epaisseur de paroi du socle"),
    ("floor_x", "210 mm", "mm", "Boite : plateau fixe, profondeur"),
    ("floor_y", "297 mm", "mm", "Boite : plateau fixe, largeur"),
    ("panel_t", "3 mm", "mm", "Epaisseur des panneaux PVC"),
    ("wall_h", "210 mm", "mm", "Hauteur des murs arriere et cote"),
    ("platter_d", "160 mm", "mm", "Diametre plateau tournant"),
    ("platter_t", "6 mm", "mm", "Epaisseur plateau tournant"),
    ("platter_gap", "8 mm", "mm", "Plateau tournant au-dessus du plateau fixe"),
    ("pivot_above", "60 mm", "mm", "Axe du bras au-dessus du plateau tournant"),
    ("arm_r", "300 mm", "mm", "Distance objectif - axe"),
    ("arm_a", "20 mm", "mm", "Profile alu du bras"),
    ("counter_l", "50 mm", "mm", "Bras de contrepoids"),
    ("phone_w", "75 mm", "mm", "Telephone, largeur"),
    ("phone_h", "150 mm", "mm", "Telephone, hauteur"),
    ("phone_t", "8 mm", "mm", "Telephone, epaisseur"),
    ("lens_inset", "20 mm", "mm", "Objectif depuis les bords"),
    ("rail_w", "80 mm", "mm", "Interface module bras : largeur du rail"),
    ("rail_h", "30 mm", "mm", "Interface module bras : hauteur du rail"),
    ("rail_t", "8 mm", "mm", "Interface module bras : epaisseur du rail"),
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


def span(comp, x0, x1, y0, y1, z0, z1, name):
    return box(comp, abs(x1 - x0), abs(y1 - y0), abs(z1 - z0), (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2, name)


def run(context):
    ui = None
    try:
        app = adsk.core.Application.get()
        ui = app.userInterface
        doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        design = adsk.fusion.Design.cast(app.activeProduct)
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        root = design.rootComponent

        for name, expr, unit, comment in PARAMS:
            design.userParameters.add(name, adsk.core.ValueInput.createByString(expr), unit, comment)
        g = lambda n: P(design, n)  # noqa: E731  (cm ou rad)

        # Repère : origine au centre du plateau tournant, au sol, Z haut, caméra côté +X.
        sx, sy, sh, wall = g("socle_x"), g("socle_y"), g("socle_h"), g("wall")
        fx, fy, pt, wh = g("floor_x"), g("floor_y"), g("panel_t"), g("wall_h")
        pd, ptk, gap = g("platter_d"), g("platter_t"), g("platter_gap")
        arm_r, a, cl = g("arm_r"), g("arm_a"), g("counter_l")
        pw, ph, pth, li = g("phone_w"), g("phone_h"), g("phone_t"), g("lens_inset")
        elevation = g("elevation")
        floor_z = sh
        floor_top = floor_z + pt
        top_z = floor_top + gap
        pivot_z = top_z + g("pivot_above")
        x_back, y_side = -fx / 2, -fy / 2
        rw, rh, rt = g("rail_w"), g("rail_h"), g("rail_t")
        rail_y = sy / 2
        arm_y = rail_y + rt + 1.4
        tower_y = arm_y + 3.0

        # Socle
        socle = new_comp(root, "Socle").component
        span(socle, -sx / 2, sx / 2, -sy / 2, sy / 2, 0, sh, "Socle")
        pocket = span(socle, -sx / 2 + wall, sx / 2 - wall, -sy / 2 + wall, sy / 2 - wall, 0, sh - wall, "poche")
        tools = adsk.core.ObjectCollection.create()
        tools.add(pocket)
        ci = socle.features.combineFeatures.createInput(socle.bRepBodies.itemByName("Socle"), tools)
        ci.operation = adsk.fusion.FeatureOperations.CutFeatureOperation
        socle.features.combineFeatures.add(ci)
        # Interface du module bras (face +Y) : rail + connecteur 4 contacts
        span(socle, -rw / 2, rw / 2, rail_y, rail_y + rt, sh / 2 - rh / 2, sh / 2 + rh / 2, "Rail module bras")
        span(socle, -0.8, 0.8, rail_y + rt, rail_y + rt + 0.2, sh / 2 - 0.5, sh / 2 + 0.5, "Connecteur 4 contacts")

        # Boîte 3 faces : plateau fixe (percé), mur arrière (-X), mur de côté (-Y)
        boite = new_comp(root, "Boite 3 faces").component
        span(boite, x_back, -x_back, y_side, -y_side, floor_z, floor_top, "Plateau fixe")
        hole = cylinder(boite, pd + 0.6, pt + 0.2, floor_z - 0.1, name="trou")
        tools = adsk.core.ObjectCollection.create()
        tools.add(hole)
        ci = boite.features.combineFeatures.createInput(boite.bRepBodies.itemByName("Plateau fixe"), tools)
        ci.operation = adsk.fusion.FeatureOperations.CutFeatureOperation
        boite.features.combineFeatures.add(ci)
        span(boite, x_back - pt, x_back, y_side - pt, -y_side, floor_z, floor_top + wh, "Mur arriere")
        span(boite, x_back, -x_back, y_side - pt, y_side, floor_z, floor_top + wh, "Mur cote")

        # Plateau tournant + couronne GT2 + roulement
        plat = new_comp(root, "Plateau tournant").component
        cylinder(plat, pd, ptk, top_z - ptk, name="Plateau")
        cylinder(plat, 10.0, top_z - ptk - floor_z + 0.4, floor_z - 0.4, name="Moyeu")
        ring(plat, 18.0, 16.8, 0.6, floor_z - 1.0, name="Couronne GT2")
        ring(plat, 16.0, 11.0, 0.8, floor_z - 0.6, name="Roulement lazy susan")

        # Électronique (encombrements)
        elec = new_comp(root, "Electronique").component
        box(elec, 4.23, 4.23, 4.0, -6.0, -9.5, wall + 2.1, name="NEMA17 plateau")
        box(elec, 8.0, 6.0, 1.5, 5.0, -10.0, wall + 0.9, name="Carte ESP32 + drivers")

        # Module bras : tour (+Y, hors de la boîte) avec sa patte sur le rail, + motoréducteur
        tour = new_comp(root, "Module bras - tour").component
        h = pivot_z + 3.0
        box(tour, 4.0, 3.0, h, 0, tower_y, h / 2, name="Tour")
        span(tour, -rw / 2 - 1.0, rw / 2 + 1.0, rail_y + rt, tower_y, 0, sh / 2 + rh / 2 + 0.6, "Patte sur rail")
        y_gb = tower_y + 1.5 + 2.2
        box(tour, 5.0, 4.0, 5.0, 0, y_gb, pivot_z, name="Reducteur vis sans fin")
        box(tour, 4.23, 4.23, 4.0, 0, y_gb, pivot_z - 4.5, name="NEMA17 bras")

        # Bras à 0° : téléphone en paysage, écran vers l'utilisateur (+X), objectif sur l'axe (arm_r, 0, pivot_z)
        bras_occ = new_comp(root, "Module bras - bras")
        bras = bras_occ.component
        ph_x0 = arm_r
        ph_zhi = pivot_z + li
        ph_zlo = ph_zhi - pw
        ph_yhi = li
        ph_ylo = ph_yhi - ph
        ph_yc, ph_zc = (ph_ylo + ph_yhi) / 2, (ph_zlo + ph_zhi) / 2
        attach_x = ph_x0 - 0.6
        plate_x0 = attach_x - 0.6
        bar_x = plate_x0 - a / 2
        z_low = ph_zlo - 2.5
        span(bras, -cl, bar_x + a / 2, arm_y - a / 2, arm_y + a / 2, pivot_z - a / 2, pivot_z + a / 2, "Bras radial")
        span(bras, bar_x - a / 2, bar_x + a / 2, arm_y - a / 2, arm_y + a / 2, z_low - a / 2, pivot_z - a / 2, "Descente")
        span(bras, bar_x - a / 2, bar_x + a / 2, ph_yc - a / 2, arm_y - a / 2, z_low - a / 2, z_low + a / 2, "Traverse basse")
        span(bras, bar_x - a / 2, bar_x + a / 2, ph_yc - a / 2, ph_yc + a / 2, z_low + a / 2, ph_zc, "Potence")
        span(bras, plate_x0, attach_x, ph_yc - 2.5, ph_yc + 2.5, ph_zc - 2.5, ph_zc + 2.5, "Attache rapide")
        span(bras, -cl - 3.0, -cl + 1.0, arm_y - 2.5, arm_y + 2.5, pivot_z - 2.5, pivot_z + 2.5, "Contrepoids")
        span(bras, ph_x0, ph_x0 + pth, ph_ylo, ph_yhi, ph_zlo, ph_zhi, "Telephone (ecran vers +X)")

        # Accessoires : MagSafe (visible) et pince classique (masquée)
        mag_occ = new_comp(bras, "Accessoire MagSafe")
        mag = mag_occ.component
        pl = mag.constructionPlanes.createInput()
        pl.setByOffset(mag.yZConstructionPlane, adsk.core.ValueInput.createByReal(attach_x))
        sk = mag.sketches.add(mag.constructionPlanes.add(pl))
        # le plan YZ a ses axes de croquis (Y, Z) inversés selon la version : on passe par modelToSketchSpace
        c = sk.modelToSketchSpace(adsk.core.Point3D.create(attach_x, ph_yc, ph_zc))
        sk.sketchCurves.sketchCircles.addByCenterRadius(c, 2.8)
        b = extrude_profile(mag, sk, 0.6).bodies.item(0)
        b.name = "Palet MagSafe 56 mm"
        pin_occ = new_comp(bras, "Accessoire pince")
        pin = pin_occ.component
        span(pin, attach_x, ph_x0, ph_yc - 1.0, ph_yc + 1.0, ph_zlo - 0.8, ph_zhi + 0.8, "Barre de pince")
        for z0, z1 in ((ph_zlo - 0.8, ph_zlo), (ph_zhi, ph_zhi + 0.8)):
            span(pin, attach_x, ph_x0 + pth + 0.3, ph_yc - 1.0, ph_yc + 1.0, z0, z1, "Machoire")
        pin_occ.isLightBulbOn = False

        m = adsk.core.Matrix3D.create()
        m.setToRotation(-elevation, adsk.core.Vector3D.create(0, 1, 0), adsk.core.Point3D.create(0, 0, pivot_z))
        bras_occ.transform = m
        if design.snapshots.hasPendingSnapshot:
            design.snapshots.add()

        app.activeViewport.fit()
        ui.messageBox("Prototype cree. Parametres : Modifier > Parametres.\n"
                      "Pince classique : rendre visible le composant 'Accessoire pince'.\n"
                      "Autre pose du bras : changer 'elevation' et relancer le script.")
    except Exception:
        if ui:
            ui.messageBox("Echec :\n{}".format(traceback.format_exc()))
