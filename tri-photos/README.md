# Cube photo : trier les photos par vue, sans scanner

Page web pour téléphone : un cube 3D dont chaque face (6), arête (12 : vues 3/4, plongées, contre-plongées) et
coin (8 : vues iso) est une prise de vue. On touche un élément, l'appareil photo s'ouvre, la photo est rangée
dans cette vue. Export : un zip au format `photo-to-cad/project@2` (voir `docs/format-projet.md`).

- `index.html` : la page (publiée comme artefact, rien à installer).
- `feuilles_orientation.py` : génère la feuille A3 et le panneau 1 m × 1 m, recto verso (PDF + JSON des repères).
  Mêmes couleurs que les faces du cube. Recto : objet debout (centre = dessous). Verso : objet couché sur son
  avant (centre = avant, dessus côté photographe, dessous au fond). La page propose 6 positions (face posée sur la
  feuille) ; seules « debout » et « sur l'avant » ont des couleurs concordantes, les autres sont notées dans le zip.

## Choix techniques

- **Appareil photo** : `<input type=file capture=environment>`, qui ouvre l'appli Appareil photo du téléphone
  avec tous ses objectifs (0,5×, 1×, 2×). `getUserMedia` (caméra dans la page) ne donne pas un accès fiable aux
  différents objectifs et est bloqué dans les artefacts claude.ai.
- **Objectif** : lu dans l'EXIF de la photo (`FocalLengthIn35mmFilm`, `DigitalZoomRatio`, sinon `FocalLength`).
  Classement par focale équivalente 24×36 : ≤ 18 mm ultra grand-angle, ≤ 36 mm 1×, ≤ 75 mm 2×, ≤ 150 mm 5×.
  Correction manuelle possible ; `lens.source` vaut `exif` ou `manuel`.
- **GPS** : le bloc GPS de l'EXIF est effacé à l'import (`gps_removed`).
- **Stockage** : IndexedDB du navigateur (photos d'origine + vignettes), conservé entre les visites.

## Ajouts au manifeste `projet.json` (compatibles `@2`)

`photos[].view_type` (face, arete, coin, detail), `photos[].view_direction` (vecteur objet → appareil, repère
objet X droite, Y arrière, Z haut), `photos[].lens`, `photos[].notes`, `photos[].view_notes`, `scale_reference`,
`view_catalog`, `rig.reference_sheet`, `photos[].object_placement` (debout, couche-sur-avant|arriere|gauche|droite, a-l-envers), `photos[].sheet_side`.
`rig.type` vaut `none` : les marqueurs A3 (recto 90-93, verso 80-83) et panneau (recto 94-97, verso 84-87)
sont décrits dans les JSON des feuilles, pas encore exploités par l'analyse.

## Boîte PVC 1 m (dessous, arrière, côté)

`boite_pvc.py` génère `mur_arriere_1m.pdf` et `mur_cote_1m.pdf` (recto GAUCHE, verso DROITE), sur le même modèle
que le dessous : carré central blanc, 4 bandes aux couleurs des faces voisines vues de l'intérieur
(bas = DESSOUS, haut = DESSUS). Avec `panneau_orientation_1m.pdf` posé au sol, ils forment l'intérieur d'un cube, qui sert aussi de fond
photo. `boite_pvc_1m.json` donne les coins de tous les marqueurs dans le repère de la boîte (origine au centre du
dessous, X droite, Y fond, Z haut). Assemblage supposé : murs posés au sol contre les bords du dessous, à
l'extérieur ; `pvc_thickness_mm` (3 mm par défaut) est à mesurer. Marqueurs : arrière 72-75, gauche 76-79,
droite 88, 89, 98, 99. Les textes des feuilles se lisent depuis le côté qu'ils nomment.

Panneaux 1 m (dessous et murs) : carré central blanc de 800 mm, bandes de 100 mm jusqu'au bord (les couleurs se rejoignent
aux jonctions de la boîte), réglets 0-800 mm dans les bandes (servent aussi de contrôle d'impression), repères de 64 mm dans les coins.

## Plaques PVC 2440 × 1220 (impression + découpe CNC)

`python3 plaques_pvc.py` refait le dossier `plaques/` : les trois panneaux de la boîte imprimés sans marge sur deux
plaques de 2440 × 1220, puis détourés à la CNC.

- Plaque 1 : dessous à gauche, mur de côté (côté gauche) à droite. Plaque 2 : mur de côté droit
  à gauche, mur arrière à droite (deux murs de côté : on monte celui qu'on veut). Recto seul pour
  l'instant (`recto_verso` dans `PLAQUES` pour ajouter les versos).
- Panneaux calés en bas à droite de la plaque, à 20 mm des bords, 40 mm entre eux ; la découpe se cale sur ce coin.
- `plaqueN_visuel.pdf` (bord perdu 5 mm, tout en CMJN, noir = K seul) et `plaqueN_trait_coupe.pdf` (trait rouge « CutContour » seul), superposables,
  rien d'autre (ni contour, ni cible, ni texte).
- `plaqueN_trait_coupe.dxf` : le trait de coupe rouge seul (calque DECOUPE).
- `plaqueN_decoupe.dxf` / `.svg` : mêmes coordonnées (origine coin bas-gauche, côté recto, mm). Calques DECOUPE et
  PLAQUE (contour, à ne pas usiner).
