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

## Plaques 2440 × 1220 : mélaminé blanc 19 mm, impression + usinage CNC

`python3 plaques_pvc.py` refait le dossier `plaques/` (détails dans l'en-tête du script).

- Quatre panneaux au même format : faces imprimées de 1000 × 1000, dessin inchangé. Assemblage en onglet à 45°
  (dessous : chants gauche, droit, arrière ; murs de côté : bas et arrière ; mur arrière : bas, gauche, droite),
  tenu par des Clamex P démontables, 3 par onglet (100, 500, 900 mm). Les faces arrière débordent de 19 mm sur
  les chants en onglet.
- Plaque 1 : dessous + mur de côté gauche. Plaque 2 : mur de côté droit + mur arrière.
- `plaqueN_visuel.pdf` (CMJN, bord perdu 5 mm), `plaqueN_trait_coupe.pdf` / `.dxf` (trait rouge seul).
- `plaqueN_usinage.dxf` : DECOUPE_DROITE, CHANFREIN_45, EMPREINTE (face arrière), CLAMEX, PLAQUE.

## Boîte mélaminé (STEP de Romain) : 600 ou 640 de partie visible

`python3 boite_melamine.py [V]` puis `python3 vue_melamine_3d.py [V]` refont `melamine_<V>/` (V = 600 par défaut ;
640 = STEP « carré int. 500x500 », carré intérieur de 500). Panneau imprimé d'un côté, usiné de l'autre :
- `visuel.pdf` (CMJN) et `visuel.dxf` : vus côté imprimé ;
- `trait_coupe.pdf` et `trait_coupe.dxf` : vus côté usinage (panneau retourné gauche-droite) : découpe, poches
  Cabineo X relevées dans le STEP (ouverture, profondeurs 2,1 et 13,1), trous Ø 5 traversants ;
- `boite_melamine.json` (repères dans le repère de la boîte), `vue_3d.png`.
Usinages : `cabineo_step600.json`, `cabineo_step640.json` (extraits des STEP avec OCP). Bord perdu 20 mm,
bandes prolongées sur les parties cachées (19 mm).
