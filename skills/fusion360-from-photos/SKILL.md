---
name: fusion360-from-photos
description: Modéliser dans Fusion 360 un objet photographié avec l'appli photo-to-cad (boîte à mires ChArUco) - mesurer sur les photos via le connecteur MCP photo-to-cad puis générer un script Fusion 360 paramétrique. À utiliser quand l'utilisateur demande de modéliser, mesurer ou recréer en CAO un objet qu'il a pris en photo.
---

<!-- Copie de p2c/modeling_guide.md (le serveur MCP sert le même texte via get_modeling_guide). Ne pas modifier ici : éditer le guide puis lancer `python skills/build_skill.py`. -->

# Modéliser un objet photographié dans la boîte photo-to-cad

Ce guide sert à Claude quand l'utilisateur demande « modélise l'objet que j'ai pris en photo ».
Les photos ont été prises dans la boîte de capture à mires ChArUco ; le serveur MCP photo-to-cad
(distant ou local) donne accès aux projets et aux outils de mesure.

## Repère et unités

- Tout est en **millimètres**, dans le repère de la boîte : origine au coin intérieur avant-gauche du fond,
  **X vers la droite**, **Y vers l'arrière**, **Z vers le haut**. L'objet est posé sur le fond (z = 0).
- Pour une mire seule posée à plat, l'origine est le coin avant-gauche de la mire, mêmes axes.
- Les pixels (u, v) se lisent sur l'image **d'origine** : origine en haut à gauche, u vers la droite, v vers le bas.
  `view_photo` dessine des graduations magenta dans ce repère, même quand l'aperçu est réduit.

## Démarche

1. **Trouver le projet** : `list_projects` (le plus récent en premier). Si l'utilisateur ne précise rien, prendre
   le dernier projet terminé. Vérifier avec `get_project` que les photos sont toutes reçues.
2. **Analyser** : `analyze_project`. Chaque photo doit avoir une pose de qualité « bonne » ou « moyenne »
   (erreur de reprojection < 3 px). Une photo sans pose ne sert qu'à regarder, pas à mesurer. Si la calibration
   est « default », prévenir que les cotes seront moins précises (prévoir 1 à 2 % d'erreur).
3. **Regarder** : `view_photo` sur chaque vue (face, droite, dessus, 45°) pour comprendre la forme. Décrire
   l'objet à l'utilisateur en une ou deux phrases et décomposer en volumes simples : pavés, cylindres, perçages,
   congés, contours extrudés, pièces de révolution.
4. **Mesurer** : choisir les points qui définissent chaque volume (coins, extrémités de diamètres, centres de trous).
   - Pointer chaque point sur **au moins deux photos** séparées de plus de 20° et appeler `measure_points`
     avec le même `label`. Utiliser `zoom_photo` pour viser au pixel près ; un pixel d'erreur vaut environ
     0,1 à 0,3 mm à la distance habituelle.
   - Pour un contour posé sur le fond, ou une face horizontale de hauteur connue, `measure_on_plane`
     avec `plane: "z=0"` ou `"z=<hauteur>"` suffit avec une seule photo bien en face (vue de dessus).
   - `rectify_plane` donne une vue orthogonale à l'échelle d'un plan (« z=40 » pour le dessus d'une pièce de
     40 mm) : on y lit directement les cotes grâce au quadrillage de 10 mm. Seuls les points situés dans ce plan
     sont à l'échelle ; les parties plus hautes paraissent décalées et agrandies.
   - Le dessous de l'objet n'est visible que sur la vue « dessous » (objet retourné) : ne pas mélanger ses points
     avec ceux des autres vues, l'objet a bougé. Mesurer sur cette vue seule avec `measure_on_plane` (z=0).
5. **Contrôler** : recouper chaque cote importante par deux chemins (deux arêtes parallèles, deux diamètres
   perpendiculaires, hauteur par z et par longueur d'arête verticale). `check_overlay` dessine des pavés ou des
   segments 3D sur une photo : si les traits rouges ne tombent pas sur les arêtes réelles, la mesure est fausse.
   Écarter les résidus `reproj_px` supérieurs à 4 px (point mal pointé) et les angles de rayons inférieurs à 10°.
6. **Proposer les cotes** à l'utilisateur dans un tableau (cote, valeur mesurée, valeur arrondie proposée),
   arrondies au 0,5 mm, ou à la valeur normalisée évidente (Ø 8 pour un trou de vis M8 mesuré à 8,2). Demander
   confirmation ou correction avant de générer le modèle, surtout pour les cotes fonctionnelles (entraxes,
   diamètres d'emboîtement). Enregistrer le résultat avec `save_measurements`.
7. **Modéliser** :
   - Formes simples (pavés, cylindres, perçages, contours polygonaux, congés et chanfreins sur arêtes verticales) :
     `fusion_script` génère un script Fusion 360 paramétrique et vérifié.
   - Autres formes : écrire le script à la main avec le gabarit ci-dessous.
   - Placer l'origine du modèle sur un point fonctionnel de l'objet (coin avant-gauche du dessous en général), et
     non dans le repère de la boîte : soustraire ce point de toutes les coordonnées mesurées.
8. **Livrer** : donner le script et la marche à suivre dans Fusion 360 : Utilitaires > Scripts et compléments >
   « + » > créer un script, coller le code, Exécuter. Rappeler que les cotes sont des paramètres utilisateur
   modifiables (Modifier > Modifier les paramètres). Avec le serveur local, `export_file` copie le script dans le
   dossier des scripts Fusion :
   - Windows : `%APPDATA%\Autodesk\Autodesk Fusion 360\API\Scripts\<nom>\<nom>.py`
   - macOS : `~/Library/Application Support/Autodesk/Autodesk Fusion 360/API/Scripts/<nom>/<nom>.py`

## Précision à annoncer

Avec la boîte et 7 à 9 photos nettes : environ ±0,3 mm sur les cotes pointées sur deux vues ou plus,
±0,5 mm sur une vue redressée, davantage sur les arêtes arrondies ou floues. Les objets brillants, transparents
ou très sombres se pointent mal : le dire et demander une cote au pied à coulisse pour les cotes critiques.

## Gabarit de script Fusion 360

```python
import traceback
import adsk.core
import adsk.fusion

PARAMS = {"long": 90.0, "larg": 60.0, "haut": 40.0}  # mm, issues des mesures confirmées
MM = 0.1  # l'API travaille en cm


def run(context):
    app = adsk.core.Application.get()
    ui = app.userInterface
    try:
        app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        design = adsk.fusion.Design.cast(app.activeProduct)
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        for k, v in PARAMS.items():
            design.userParameters.add(k, adsk.core.ValueInput.createByString(f"{v} mm"), "mm", "photo-to-cad")
        root = design.rootComponent
        sk = root.sketches.add(root.xYConstructionPlane)
        rect = sk.sketchCurves.sketchLines.addTwoPointRectangle(
            adsk.core.Point3D.create(0, 0, 0), adsk.core.Point3D.create(PARAMS["long"] * MM, PARAMS["larg"] * MM, 0))
        H = adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation
        V = adsk.fusion.DimensionOrientations.VerticalDimensionOrientation
        d = sk.sketchDimensions.addDistanceDimension(rect.item(0).startSketchPoint, rect.item(0).endSketchPoint, H,
                                                     adsk.core.Point3D.create(4.5, -1, 0))
        d.parameter.expression = "long"
        d = sk.sketchDimensions.addDistanceDimension(rect.item(1).startSketchPoint, rect.item(1).endSketchPoint, V,
                                                     adsk.core.Point3D.create(10, 3, 0))
        d.parameter.expression = "larg"
        ext = root.features.extrudeFeatures
        inp = ext.createInput(sk.profiles.item(0), adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
        inp.setDistanceExtent(False, adsk.core.ValueInput.createByString("haut"))
        ext.add(inp)
        # Autres opérations utiles :
        #  - plan décalé : pi = root.constructionPlanes.createInput(); pi.setByOffset(root.xYConstructionPlane, VI("haut"))
        #  - cercle : sk.sketchCurves.sketchCircles.addByCenterRadius(centre, rayon_cm) ; cote : sketchDimensions.addDiameterDimension
        #  - perçage traversant : extrusion Cut avec inp.setAllExtent(adsk.fusion.ExtentDirections.NegativeExtentDirection)
        #  - révolution : root.features.revolveFeatures.createInput(profil, axe, op) puis setAngleExtent(False, VI("360 deg"))
        #  - congé : root.features.filletFeatures.createInput(); addConstantRadiusEdgeSet(arêtes, VI("2 mm"), True)
        app.activeViewport.fit()
    except Exception:
        ui.messageBox("Échec :\n" + traceback.format_exc())
```

Règles : toujours passer par des paramètres utilisateur et des cotes d'esquisse liées (`parameter.expression`),
pour que l'utilisateur puisse corriger une cote sans tout refaire ; une esquisse par profil ; extrusions dans
l'ordre « corps principal, ajouts (Join), enlèvements (Cut), congés et chanfreins en dernier ».
